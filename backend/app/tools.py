"""
tools.py — Herramientas que el agente puede llamar.

El agente NO escribe SQL ni Cypher: solo invoca estas funciones con
parámetros. La consistencia la garantizan la capa semántica y el grafo.
"""
from app import db, semantic, timewin, graph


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
                                    "description": "dimensiones para desglosar: turno, grupo, equipo, pala, unidad, material, destino_tipo, razon, categoria"},
                    "filtros": {"type": "object",
                                "description": "filtros, ej: {'grupo_equipo':'carguio'} para palas, o {'grupo':'G1'}, {'material':'Mineral Media'}"},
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
]

DISPATCH = {
    "listar_metricas": listar_metricas,
    "consultar_metrica": consultar_metrica,
    "diagnostico_causa_raiz": diagnostico_causa_raiz,
}


def ejecutar(ctx, nombre, args):
    fn = DISPATCH.get(nombre)
    if not fn:
        return {"error": f"herramienta desconocida: {nombre}"}
    try:
        return fn(ctx, **args)
    except Exception as ex:  # nunca tumbar el loop del agente
        return {"error": str(ex)}
