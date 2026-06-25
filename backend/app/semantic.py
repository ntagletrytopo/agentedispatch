"""
semantic.py — Motor de la capa semántica.

Toma el nombre de una métrica, los cortes (group_by), la ventana de tiempo
y los filtros, y COMPILA el SQL correcto contra DuckDB. El LLM nunca ve esto:
solo elige nombre de métrica y cortes. Aquí vive la lógica de negocio.
"""
from pathlib import Path
import math
import yaml

CFG = Path(__file__).resolve().parent.parent / "config" / "semantic_layer.yaml"


def load_layer() -> dict:
    return yaml.safe_load(CFG.read_text(encoding="utf-8"))


def list_metrics(layer: dict):
    return [
        {"metrica": k, "label": v["label"], "descripcion": v["descripcion"],
         "formato": v.get("formato", "decimal"), "base": v["base"]}
        for k, v in layer["metrics"].items()
    ]


def list_dimensiones(layer: dict):
    return list(layer["dimensiones"].keys())


def _col(layer, dim, base):
    spec = layer["dimensiones"].get(dim)
    if not spec:
        return None
    return spec.get(f"tabla_{base}")


def build_sql(layer, metric, win, group_by=None, filtros=None) -> str:
    m = layer["metrics"][metric]
    base = m["base"]
    # group_by puede venir como string ('grupo') o lista (['grupo']) desde el LLM
    if isinstance(group_by, str):
        group_by = [group_by]
    group_by = group_by or []
    filtros = dict(filtros or {})
    where = []

    # ---- tiempo ----
    ini, fin, tipo = win.get("ini"), win.get("fin"), win.get("tipo")
    if base == "states" and m.get("time_weighted"):
        # duración recortada a la ventana (overlap clip)
        dur = (f"greatest(0, date_diff('second', "
               f"greatest(moment, TIMESTAMP '{ini}'), "
               f"least(currenttime, TIMESTAMP '{fin}')))")
        src = f"(SELECT *, {dur} AS dur FROM states "
        src += f"WHERE currenttime >= TIMESTAMP '{ini}' AND moment <= TIMESTAMP '{fin}')"
    else:
        src = base
        tcol = m.get("time_column")
        if tcol and ini and fin:
            where.append(f"{tcol} BETWEEN TIMESTAMP '{ini}' AND TIMESTAMP '{fin}'")

    # ---- filtro por grupo de equipo (carguío/transporte/chancado) ----
    ge = filtros.pop("grupo_equipo", None)
    if ge and base == "states":
        units = layer["grupos_equipo"].get(ge, [])
        lst = ",".join(f"'{u}'" for u in units)
        where.append(f"unit IN ({lst})")

    # ---- filtros por dimensión ----
    for dim, val in filtros.items():
        col = _col(layer, dim, base) or dim
        vals = val if isinstance(val, list) else [val]
        lst = ",".join(f"'{v}'" for v in vals)
        where.append(f"{col} IN ({lst})")

    # ---- group by ----
    gcols, gsel = [], []
    for dim in group_by:
        col = _col(layer, dim, base)
        if col:
            gcols.append(col)
            gsel.append(f"{col} AS {dim}")

    sel = (", ".join(gsel) + ", " if gsel else "") + f"({m['expr']}) AS valor"
    sql = f"SELECT {sel} FROM {src}"
    if where:
        sql += " WHERE " + " AND ".join(where)
    if gcols:
        sql += " GROUP BY " + ", ".join(gcols) + " ORDER BY valor DESC"
    return sql


def run_metric(con, layer, metric, win, group_by=None, filtros=None):
    if metric not in layer["metrics"]:
        return {"error": f"métrica '{metric}' no existe", "disponibles": list(layer["metrics"])}
    m = layer["metrics"][metric]
    sql = build_sql(layer, metric, win, group_by, filtros)
    rows = con.execute(sql).df().to_dict(orient="records")
    # sanea nan (grupo sin datos en la ventana) -> None, para no romper el JSON
    for row in rows:
        for k, v in row.items():
            if isinstance(v, float) and math.isnan(v):
                row[k] = None

    out = {
        "metrica": metric,
        "label": m["label"],
        "formato": m.get("formato", "decimal"),
        "ventana": win.get("etiqueta"),
        "filas": rows,
        "sql": sql,          # explicabilidad: qué se ejecutó exactamente
    }

    # Guardia: un ratio (utilización/disponibilidad/uso efectivo) agrupado por
    # 'razon' o 'categoria' NO es interpretable (cada razón es de un solo
    # estado -> el ratio da ~100% en todas). Avisar y orientar a la métrica
    # correcta para causa raíz.
    gb = [group_by] if isinstance(group_by, str) else (group_by or [])
    if m.get("formato") == "pct" and any(g in ("razon", "categoria") for g in gb):
        out["nota"] = (
            f"Agrupar '{metric}' (un ratio) por {', '.join(gb)} no es interpretable: "
            "cada razón/categoría pertenece a un solo estado, así que el ratio da ~100% "
            "en todas. Para la causa raíz de una baja utilización usa la métrica "
            "'horas_demora' agrupada por 'razon' (cuánto tiempo se perdió por cada motivo) "
            "y compárala con 'horas_efectivas'."
        )
    return out
