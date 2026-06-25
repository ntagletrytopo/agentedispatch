"""
tools.py — Herramientas que el agente puede llamar.

El agente NO escribe SQL ni Cypher: solo invoca estas funciones con
parámetros. La consistencia la garantizan la capa semántica y el grafo.
"""
import math
from app import db, semantic, timewin, graph


def _num(v, nd=1):
    """Redondea si es número; nan/None -> None (JSON-safe)."""
    if isinstance(v, (int, float)) and not math.isnan(v):
        return round(v, nd)
    return None


class Contexto:
    """Carga datos, capa semántica y grafo una sola vez (al iniciar el server)."""
    def __init__(self):
        self.con = db.connect()
        self.layer = semantic.load_layer()
        self.g = graph.build_graph(self.con)
        self.now = db.now_ts(self.con)


# ---------------------- herramientas ----------------------

def listar_metricas(ctx: Contexto):
    return {"ahora": ctx.now,
            "metricas": semantic.list_metrics(ctx.layer),
            "dimensiones": semantic.list_dimensiones(ctx.layer)}


def consultar_metrica(ctx: Contexto, metrica, ventana=None, agrupar_por=None, filtros=None):
    win = timewin.resolve(ctx.con, ventana)
    return semantic.run_metric(ctx.con, ctx.layer, metrica, win,
                               group_by=agrupar_por, filtros=filtros)


def diagnostico_causa_raiz(ctx: Contexto, ventana=None):
    """Diagnóstico ejecutivo de un turno: envío mina vs turno anterior +
    causas (demoras por razón, cola chancado, mantención) desde el grafo."""
    win = timewin.resolve(ctx.con, ventana)
    turno = win.get("turno")
    if not turno:
        return {"error": "el diagnóstico requiere una ventana de tipo turno"}

    actual = semantic.run_metric(ctx.con, ctx.layer, "envio_mina", win)["filas"]
    envio_actual = actual[0]["valor"] if actual else 0
    envio_ant = None
    if win.get("turno_anterior"):
        wa = dict(win); wa["turno"] = win["turno_anterior"]
        # rango del turno anterior
        wa = timewin.resolve(ctx.con, "turno anterior")
        prev = semantic.run_metric(ctx.con, ctx.layer, "envio_mina", wa)["filas"]
        envio_ant = prev[0]["valor"] if prev else None

    util = semantic.run_metric(ctx.con, ctx.layer, "utilizacion", win,
                               filtros={"grupo_equipo": "carguio"})["filas"]
    causas = graph.causa_raiz(ctx.g, turno)

    delta = None
    if envio_ant:
        delta = round(100.0 * (envio_actual - envio_ant) / envio_ant, 1)

    return {
        "turno": turno,
        "envio_mina_t": round(envio_actual),
        "envio_mina_turno_anterior_t": round(envio_ant) if envio_ant else None,
        "variacion_pct": delta,
        "utilizacion_carguio_pct": round(util[0]["valor"], 1) if util and util[0]["valor"] else None,
        "demoras_por_razon_h": causas["demoras_por_razon"],
        "cola_chancado": causas["cola_chancado"],
        "mantencion_carguio_h": causas["mantencion_carguio"],
    }


# ---------------------- herramientas especialistas ----------------------

# Componentes del tiempo de ciclo (columna en `ciclos` -> etiqueta legible).
_COMPONENTES_CICLO = [
    ("emptytravelduration", "viaje_vacio"),
    ("queue_pala", "cola_pala"),
    ("spottime", "aculatamiento"),
    ("loadingtime", "carga"),
    ("fulltravelduration", "viaje_cargado"),
    ("cola_descarga", "cola_descarga"),
    ("dumpingtime", "descarga"),
]


def _where_ciclos(ctx, win, filtros):
    """Cláusulas WHERE para la vista ciclos: ventana + filtros por dimensión."""
    where = [f"dumpingtimestamp BETWEEN TIMESTAMP '{win['ini']}' AND TIMESTAMP '{win['fin']}'"]
    for dim, val in (filtros or {}).items():
        if dim == "grupo_equipo":
            continue  # no aplica a ciclos
        col = semantic._col(ctx.layer, dim, "ciclos") or dim
        vals = val if isinstance(val, list) else [val]
        where.append(f"{col} IN (" + ",".join(f"'{v}'" for v in vals) + ")")
    return " AND ".join(where)


def descomponer_tiempo_ciclo(ctx: Contexto, ventana=None, filtros=None):
    """Desglosa el tiempo de ciclo promedio en sus componentes (minutos) e
    identifica el componente que más pesa (la causa raíz del ciclo): viaje
    vacío, cola en pala, aculatamiento (spotting), carga, viaje cargado, cola
    en descarga y descarga."""
    win = timewin.resolve(ctx.con, ventana)
    where = _where_ciclos(ctx, win, filtros)
    sel = ", ".join(f"avg({col}) / 60.0 AS {alias}" for col, alias in _COMPONENTES_CICLO)
    total_expr = "+".join(col for col, _ in _COMPONENTES_CICLO)
    sql = (f"SELECT {sel}, avg(({total_expr}) / 60.0) AS total_ciclo, "
           f"count(*) AS viajes FROM ciclos WHERE {where}")
    row = ctx.con.execute(sql).df().to_dict(orient="records")
    if not row or row[0]["viajes"] == 0:
        return {"error": "sin viajes en la ventana", "ventana": win.get("etiqueta")}
    r = row[0]
    comps = {alias: _num(r[alias], 2) for _, alias in _COMPONENTES_CICLO}
    validos = {k: v for k, v in comps.items() if v is not None}
    mayor = max(validos, key=validos.get) if validos else None
    total = _num(r["total_ciclo"], 2)
    return {
        "ventana": win.get("etiqueta"),
        "viajes": int(r["viajes"]),
        "tiempo_ciclo_min": total,
        "componentes_min": comps,
        "componente_mayor": mayor,
        "componente_mayor_min": comps.get(mayor) if mayor else None,
        "componente_mayor_pct": (round(100.0 * comps[mayor] / total, 1)
                                 if mayor and total else None),
        "sql": sql,
    }


def _shifts_rango(con, n=4):
    """Últimos n turnos (más reciente primero) con su rango de tiempo."""
    rows = con.execute("""
        SELECT fullshiftname, min(shiftstarttimestamp) ini, max(shiftendtimestamp) fin
        FROM loads GROUP BY 1 ORDER BY ini DESC
    """).fetchall()
    return rows[:n]


def comparar_turnos(ctx: Contexto, metricas=None, n_turnos=4):
    """Compara KPIs entre turnos. Para cada turno calcula cada métrica pedida
    (utilización, disponibilidad, rendimiento/envío, pérdidas operacionales,
    etc.) y devuelve una tabla turno × métrica."""
    metricas = metricas or ["utilizacion", "disponibilidad", "uso_efectivo",
                            "envio_mina", "movimiento_total", "perdidas_operacionales"]
    shifts = _shifts_rango(ctx.con, n_turnos)
    tabla = []
    for nombre, ini, fin in shifts:
        win = {"tipo": "turno", "ini": str(ini), "fin": str(fin),
               "etiqueta": f"turno {nombre}", "turno": nombre}
        fila = {"turno": nombre}
        for met in metricas:
            res = semantic.run_metric(ctx.con, ctx.layer, met, win)
            filas = res.get("filas") or []
            val = filas[0]["valor"] if filas else None
            fila[met] = _num(val)
        tabla.append(fila)
    return {"metricas": metricas, "turnos": [s[0] for s in shifts], "tabla": tabla}


def analizar_cuello_botella(ctx: Contexto, ventana=None):
    """Identifica el cuello de botella entre procesos (carguío, transporte,
    chancado) comparando su utilización. El proceso con mayor utilización
    (más saturado) es la restricción: si transporte está muy utilizado y
    carguío poco, el cuello es transporte."""
    win = timewin.resolve(ctx.con, ventana)
    procesos = {}
    for proc in ("carguio", "transporte", "chancado"):
        u = semantic.run_metric(ctx.con, ctx.layer, "utilizacion", win,
                                filtros={"grupo_equipo": proc})["filas"]
        e = semantic.run_metric(ctx.con, ctx.layer, "uso_efectivo", win,
                                filtros={"grupo_equipo": proc})["filas"]
        uv = _num(u[0]["valor"]) if u else None
        ev = _num(e[0]["valor"]) if e else None
        procesos[proc] = {"utilizacion_pct": uv, "uso_efectivo_pct": ev}
    con_util = {p: v["utilizacion_pct"] for p, v in procesos.items()
                if v["utilizacion_pct"] is not None}
    cuello = max(con_util, key=con_util.get) if con_util else None
    holgura = (min(con_util, key=con_util.get) if con_util else None)
    return {
        "ventana": win.get("etiqueta"),
        "procesos": procesos,
        "cuello_de_botella": cuello,
        "utilizacion_cuello_pct": con_util.get(cuello) if cuello else None,
        "proceso_con_holgura": holgura,
        "diagnostico": (
            f"El cuello de botella es {cuello} (utilización {con_util.get(cuello)}%), "
            f"mientras {holgura} tiene holgura ({con_util.get(holgura)}%)."
            if cuello and holgura and cuello != holgura else
            "No hay datos suficientes para determinar un cuello de botella claro."
        ),
    }


# ---------------------- esquema para la API de OpenAI ----------------------

TOOLS_SPEC = [
    {
        "type": "function",
        "function": {
            "name": "listar_metricas",
            "description": "Lista las métricas y dimensiones disponibles en la capa semántica. Úsala si no estás seguro del nombre exacto de una métrica.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_metrica",
            "description": ("Consulta una métrica gobernada (utilizacion, disponibilidad, uso_efectivo, "
                            "horas_efectivas, horas_demora, envio_mina, movimiento_total, esteril, viajes, "
                            "tons_por_viaje, tiempo_ciclo_min, cola_chancado_min). "
                            "Devuelve el valor ya calculado con la fórmula correcta."),
            "parameters": {
                "type": "object",
                "properties": {
                    "metrica": {"type": "string", "description": "nombre de la métrica"},
                    "ventana": {"type": "string", "description": "expresión temporal: 'ultimas 2 horas', 'ultimo turno', 'turno actual', 'hoy'"},
                    "agrupar_por": {"type": "array", "items": {"type": "string"},
                                    "description": ("dimensiones para desglosar. IMPORTANTE: 'grupo' = cuadrilla/crew "
                                                    "(valores G1, G2) — úsala para 'por grupo'/'G1 vs G2'. 'turno' = jornada "
                                                    "A/B por fecha (ej '22-JUN-2026 A'). Otras: equipo, pala, unidad, "
                                                    "material, destino_tipo, razon, categoria. No confundas grupo con turno.")},
                    "filtros": {"type": "object",
                                "description": "filtros, ej: {'grupo_equipo':'carguio'} para palas, o {'grupo':'G1'} (cuadrilla), {'material':'Mineral Media'}"},
                },
                "required": ["metrica"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "diagnostico_causa_raiz",
            "description": ("Diagnóstico ejecutivo de un turno: compara el envío mina con el turno anterior y "
                            "entrega las causas de desvío (demoras por razón, cola en chancado, mantención de palas) "
                            "recorriendo el grafo. Úsala para preguntas tipo '¿qué afectó el envío mina / la producción?'."),
            "parameters": {
                "type": "object",
                "properties": {
                    "ventana": {"type": "string", "description": "'ultimo turno', 'turno actual', 'turno anterior'"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "descomponer_tiempo_ciclo",
            "description": ("Desglosa el tiempo de ciclo promedio en sus componentes (minutos): viaje vacío, "
                            "cola en pala, aculatamiento (spotting), carga, viaje cargado, cola en descarga y "
                            "descarga. Identifica qué componente pesa más (causa raíz del ciclo). Úsala para "
                            "preguntas de tiempos de ciclo, carga, descarga, viaje, aculatamiento y colas."),
            "parameters": {
                "type": "object",
                "properties": {
                    "ventana": {"type": "string", "description": "expresión temporal: 'ultimas 2 horas', 'ultimo turno', 'hoy'"},
                    "filtros": {"type": "object", "description": "filtros por dimensión de ciclos, ej {'pala':'PA03'}, {'destino_tipo':'Chancado'}, {'grupo':'G1'}"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "comparar_turnos",
            "description": ("Compara KPIs entre turnos en una tabla turno × métrica. Úsala para 'compara X entre "
                            "turnos', rendimiento/utilización/disponibilidad/pérdidas por turno, tendencias."),
            "parameters": {
                "type": "object",
                "properties": {
                    "metricas": {"type": "array", "items": {"type": "string"},
                                 "description": "métricas a comparar (utilizacion, disponibilidad, uso_efectivo, envio_mina, movimiento_total, perdidas_operacionales, tons_por_viaje, tiempo_ciclo_min). Si se omite usa un set por defecto."},
                    "n_turnos": {"type": "integer", "description": "cuántos turnos recientes comparar (default 4)"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analizar_cuello_botella",
            "description": ("Identifica el cuello de botella entre procesos (carguío, transporte, chancado) "
                            "comparando su utilización: el proceso más saturado es la restricción. Úsala para "
                            "'¿cuál es el cuello de botella?', '¿dónde está la restricción del sistema?'."),
            "parameters": {
                "type": "object",
                "properties": {
                    "ventana": {"type": "string", "description": "expresión temporal: 'ultimo turno', 'turno actual', 'ultimas 2 horas'"},
                },
            },
        },
    },
]

DISPATCH = {
    "listar_metricas": listar_metricas,
    "consultar_metrica": consultar_metrica,
    "diagnostico_causa_raiz": diagnostico_causa_raiz,
    "descomponer_tiempo_ciclo": descomponer_tiempo_ciclo,
    "comparar_turnos": comparar_turnos,
    "analizar_cuello_botella": analizar_cuello_botella,
}


def ejecutar(ctx, nombre, args):
    fn = DISPATCH.get(nombre)
    if not fn:
        return {"error": f"herramienta desconocida: {nombre}"}
    try:
        return fn(ctx, **args)
    except Exception as ex:  # nunca tumbar el loop del agente
        return {"error": str(ex)}


def spec_for(nombres):
    """Subconjunto de TOOLS_SPEC para un especialista (por nombre de herramienta)."""
    s = set(nombres)
    return [t for t in TOOLS_SPEC if t["function"]["name"] in s]
