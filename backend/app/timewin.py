"""
timewin.py — Traduce expresiones de tiempo a rangos concretos.

En el prototipo el 'ahora' es el máximo timestamp de los datos, así que
"últimas 2 horas" o "último turno" tienen sentido sobre la muestra.
"""
import re
from datetime import timedelta
import duckdb


def _shifts(con):
    """Lista de turnos con su rango, del más reciente al más antiguo."""
    return con.execute("""
        SELECT fullshiftname,
               min(shiftstarttimestamp) AS ini,
               max(shiftendtimestamp)   AS fin
        FROM loads
        GROUP BY 1
        ORDER BY ini DESC
    """).fetchall()


def resolve(con, expr: str | None):
    """
    Devuelve dict: {tipo, ini, fin, etiqueta, turno?, turno_anterior?}
    tipo ∈ {'ventana','turno','todo'}.
    """
    now = con.execute("SELECT max(currenttime) FROM states").fetchone()[0]
    e = (expr or "").lower().strip()
    shifts = _shifts(con)

    # "últimas N horas/minutos"
    m = re.search(r"[uú]ltim[ao]s?\s+(\d+)\s*(h|hora|horas|min|minuto|minutos)", e)
    if m:
        n = int(m.group(1))
        delta = timedelta(hours=n) if m.group(2).startswith("h") else timedelta(minutes=n)
        ini = now - delta
        return {"tipo": "ventana", "ini": str(ini), "fin": str(now),
                "etiqueta": f"últimas {n} {'horas' if delta.seconds>=3600 or delta.days else 'minutos'}"}

    # "último turno" / "turno actual" / "turno anterior"
    if "turno" in e:
        # turno en curso = el que contiene 'now'; completados = fin <= now
        completados = [s for s in shifts if s[2] <= now]
        actual = next((s for s in shifts if s[1] <= now <= s[2]), shifts[0])
        if "actual" in e or "curso" in e or "este" in e:
            nombre, ini, fin = actual
            ant = completados[0][0] if completados else None
            etiq = f"turno {nombre} (en curso)"
        elif "anterior" in e or "pasado" in e:
            nombre, ini, fin = completados[1] if len(completados) > 1 else completados[0]
            ant = completados[2][0] if len(completados) > 2 else None
            etiq = f"turno {nombre}"
        else:  # "último turno" = último completado
            nombre, ini, fin = completados[0] if completados else actual
            ant = completados[1][0] if len(completados) > 1 else None
            etiq = f"turno {nombre}"
        return {"tipo": "turno", "ini": str(ini), "fin": str(fin),
                "etiqueta": etiq, "turno": nombre, "turno_anterior": ant}

    if "hoy" in e:
        d = str(now.date())
        return {"tipo": "ventana", "ini": f"{d} 00:00:00", "fin": str(now), "etiqueta": "hoy"}

    # por defecto: turno en curso (el más reciente)
    nombre, ini, fin = shifts[0]
    ant = shifts[1][0] if len(shifts) > 1 else None
    return {"tipo": "turno", "ini": str(ini), "fin": str(fin),
            "etiqueta": f"turno {nombre} (actual)", "turno": nombre, "turno_anterior": ant}
