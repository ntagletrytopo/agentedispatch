"""
timewin.py — Traduce expresiones de tiempo a rangos concretos.

En el prototipo el 'ahora' es el máximo timestamp de los datos, así que
"últimas 2 horas" o "último turno" tienen sentido sobre la muestra.
"""
import re
from datetime import timedelta, datetime, date, time
import duckdb

_MESES = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
          "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12}


def _parse_fecha(e: str):
    """Extrae una fecha de la expresión: 2026-06-21, 21-06-2026, 21-JUN-2026."""
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", e)            # ISO
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = re.search(r"(\d{1,2})[-/](\d{1,2})[-/](\d{4})", e)      # dd-mm-yyyy
    if m:
        try:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    m = re.search(r"(\d{1,2})[-/\s]([a-záéíóú]{3})[a-záéíóú]*[-/\s](\d{4})", e)  # 21-jun-2026
    if m and m.group(2) in _MESES:
        try:
            return date(int(m.group(3)), _MESES[m.group(2)], int(m.group(1)))
        except ValueError:
            return None
    return None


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

    # rango real de los datos (para acotar ventanas largas a lo que existe)
    dato_min = con.execute("SELECT min(moment) FROM states").fetchone()[0]

    # "últimas N horas/minutos"
    m = re.search(r"[uú]ltim[ao]s?\s+(\d+)\s*(h|hora|horas|min|minuto|minutos)", e)
    if m:
        n = int(m.group(1))
        delta = timedelta(hours=n) if m.group(2).startswith("h") else timedelta(minutes=n)
        ini = now - delta
        return {"tipo": "ventana", "ini": str(ini), "fin": str(now),
                "etiqueta": f"últimas {n} {'horas' if delta.seconds>=3600 or delta.days else 'minutos'}"}

    # "última semana" / "últimos N días/semanas" / "este mes"
    m = re.search(r"[uú]ltim[ao]s?\s+(\d+)?\s*(d[ií]as?|semanas?|mes(?:es)?)", e)
    if m or "semana" in e or "esta semana" in e:
        n = int(m.group(1)) if (m and m.group(1)) else 1
        unidad = (m.group(2) if m else "semana")
        if unidad.startswith("semana"):
            dias, etiq = n * 7, ("última semana" if n == 1 else f"últimas {n} semanas")
        elif unidad.startswith("mes"):
            dias, etiq = n * 30, ("último mes" if n == 1 else f"últimos {n} meses")
        else:
            dias, etiq = n, (f"último día" if n == 1 else f"últimos {n} días")
        ini = now - timedelta(days=dias)
        # acota al inicio real de los datos y avisa si la ventana excede la muestra
        if dato_min and ini < dato_min:
            ini = dato_min
            etiq += f" (datos disponibles desde {dato_min})"
        return {"tipo": "ventana", "ini": str(ini), "fin": str(now), "etiqueta": etiq}

    # "ayer" / "anteayer" -> ese día completo
    if "anteayer" in e or "ayer" in e:
        f = (now - timedelta(days=2 if "anteayer" in e else 1)).date()
        ini = datetime.combine(f, time.min)
        fin = min(datetime.combine(f, time.max), now)
        et = "anteayer" if "anteayer" in e else "ayer"
        if dato_min and fin < dato_min:
            et += " (sin datos: fuera del rango disponible)"
        return {"tipo": "ventana", "ini": str(ini), "fin": str(fin), "etiqueta": et}

    # nombre de turno literal (ej "22-JUN-2026 A")
    for nombre, ini, fin in shifts:
        if nombre.lower() in e:
            idx = [s[0] for s in shifts].index(nombre)
            ant = shifts[idx + 1][0] if idx + 1 < len(shifts) else None
            return {"tipo": "turno", "ini": str(ini), "fin": str(min(fin, now)),
                    "etiqueta": f"turno {nombre}", "turno": nombre, "turno_anterior": ant}

    # fecha específica (ej "2026-06-21", "21-06-2026", "21-JUN-2026") -> ese día
    f = _parse_fecha(e)
    if f:
        ini = datetime.combine(f, time.min)
        fin = min(datetime.combine(f, time.max), now)
        et = f"{f.day:02d}-{f.month:02d}-{f.year}"
        if dato_min and fin < dato_min:
            et += " (sin datos: fuera del rango disponible)"
        return {"tipo": "ventana", "ini": str(ini), "fin": str(fin), "etiqueta": et}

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
