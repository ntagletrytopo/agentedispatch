"""
agents.py — Equipo de agentes especialistas + orquestador.

En vez de un solo agente genérico, hay varios especialistas, cada uno con su
propio foco, prompt y subconjunto de herramientas:

  · tiempos_ciclo     — tiempos de ciclo (carga, descarga, viaje, aculatamiento,
                        colas) y su causa raíz.
  · estados_equipo    — disponibilidad y utilización desde la tabla de estados.
  · comparacion_turnos— compara KPIs entre turnos (utilización, rendimiento,
                        disponibilidad, pérdidas operacionales).
  · cuellos_botella   — identifica el cuello de botella entre procesos.

El orquestador (`responder`) clasifica la pregunta, elige el especialista
adecuado y corre su loop de tool-calling. Un solo modo de respuesta: detallado
y operativo. Nunca inventa cifras: todo número viene de una herramienta.
"""
import os
import json

from app import tools

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o")

# Base de comportamiento común a todos los especialistas (sin roles).
_BASE = """Eres un asistente de despacho de una mina de rajo abierto (cobre). Respondes de forma DETALLADA, operativa y accionable: parte por la cifra clave con su unidad y el período, y agrega el desglose relevante (por equipo, grupo, razón o componente) cuando la herramienta lo entregue.

REGLAS:
- Nunca inventes ni calcules números a mano: TODO número viene de una herramienta.
- Sé explicable: menciona la métrica/fuente y el período. Cifras con unidad.
- Si la ventana de turno está en curso, acláralo (datos parciales).
- Responde en español. No menciones cargos ni roles de usuario.
- "Ahora" del sistema = {ahora} (los datos llegan hasta ese momento)."""

ESPECIALISTAS = {
    "tiempos_ciclo": {
        "nombre": "Tiempos de ciclo",
        "descripcion": "Tiempos de ciclo: carga, descarga, viaje, aculatamiento (spotting), colas y número de viajes; encuentra qué componente es la causa raíz.",
        "herramientas": ["descomponer_tiempo_ciclo", "consultar_metrica", "diagnostico_causa_raiz", "listar_metricas"],
        "prompt": "Tu especialidad son los TIEMPOS DE CICLO. Para preguntas de carga, descarga, viaje (vacío/cargado), aculatamiento, colas o número de viajes usa descomponer_tiempo_ciclo para ver qué componente pesa más y nómbralo como la causa raíz del ciclo. Complementa con consultar_metrica (tiempo_ciclo_min, viajes, tons_por_viaje, cola_chancado_min).",
    },
    "estados_equipo": {
        "nombre": "Estados de equipo",
        "descripcion": "Disponibilidad y utilización de equipos desde la tabla de estados, con sus causas.",
        "herramientas": ["consultar_metrica", "diagnostico_causa_raiz", "listar_metricas"],
        "prompt": "Tu especialidad son los ESTADOS DE EQUIPO. Responde disponibilidad, utilización, uso efectivo y horas (efectivas/demora) con consultar_metrica, desglosando por equipo/unidad cuando ayude. Para 'carguío' usa filtros={'grupo_equipo':'carguio'}, 'transporte'->'transporte', 'chancado'->'chancado'. Si preguntan por causas de baja utilización, usa diagnostico_causa_raiz.",
    },
    "comparacion_turnos": {
        "nombre": "Comparación de turnos",
        "descripcion": "Compara KPIs entre turnos: utilización, rendimiento, disponibilidad, pérdidas operacionales.",
        "herramientas": ["comparar_turnos", "consultar_metrica", "listar_metricas"],
        "prompt": "Tu especialidad es COMPARAR TURNOS. Usa comparar_turnos para construir la tabla turno × métrica (utilizacion, disponibilidad, uso_efectivo, envio_mina, movimiento_total, perdidas_operacionales). Señala el mejor y el peor turno por cada KPI y la tendencia. Para un corte fino usa consultar_metrica con agrupar_por=['turno'].",
    },
    "cuellos_botella": {
        "nombre": "Cuellos de botella",
        "descripcion": "Identifica el cuello de botella entre procesos (carguío, transporte, chancado).",
        "herramientas": ["analizar_cuello_botella", "consultar_metrica", "descomponer_tiempo_ciclo"],
        "prompt": "Tu especialidad son los CUELLOS DE BOTELLA. Usa analizar_cuello_botella: el proceso con mayor utilización es la restricción del sistema (si transporte está muy utilizado y carguío con holgura, el cuello es transporte). Explica la diferencia de utilización entre procesos y, si aplica, qué componente del ciclo lo está causando (descomponer_tiempo_ciclo).",
    },
}

_DEFAULT = "estados_equipo"

# Palabras clave para enrutar sin LLM (modo degradado) o como respaldo.
_KEYWORDS = {
    "cuellos_botella": ["cuello", "botella", "restriccion", "saturado", "limita", "limitante"],
    "comparacion_turnos": ["compar", "entre turnos", "turno a turno", "vs turno", "tendencia", "ranking"],
    "tiempos_ciclo": ["ciclo", "tiempo de carga", "descarga", "aculat", "spotting", "viaje", "cola", "acarreo"],
    "estados_equipo": ["disponibilidad", "utilizaci", "uso efectivo", "demora", "mantenci", "estado", "reserva"],
}


def _ruta_keywords(pregunta: str) -> str:
    p = pregunta.lower()
    mejor, score = _DEFAULT, 0
    for esp, kws in _KEYWORDS.items():
        s = sum(1 for k in kws if k in p)
        if s > score:
            mejor, score = esp, s
    return mejor


def elegir_especialista(client, pregunta: str) -> str:
    """Clasifica la pregunta al especialista más adecuado (LLM + respaldo)."""
    if client is None:
        return _ruta_keywords(pregunta)
    catalogo = "\n".join(f"- {k}: {v['descripcion']}" for k, v in ESPECIALISTAS.items())
    try:
        resp = client.chat.completions.create(
            model=MODEL,
            max_tokens=20,
            temperature=0,
            messages=[
                {"role": "system", "content":
                 "Clasifica la pregunta del usuario al especialista más adecuado. "
                 "Responde SOLO con el id exacto, sin texto extra.\n" + catalogo},
                {"role": "user", "content": pregunta},
            ],
        )
        cand = (resp.choices[0].message.content or "").strip().lower()
        for k in ESPECIALISTAS:
            if k in cand:
                return k
    except Exception:
        pass
    return _ruta_keywords(pregunta)


def _loop(client, ctx, especialista: str, pregunta: str, historial=None):
    esp = ESPECIALISTAS[especialista]
    system = _BASE.format(ahora=ctx.now) + "\n\n" + esp["prompt"]
    spec = tools.spec_for(esp["herramientas"])
    messages = [{"role": "system", "content": system}]
    messages += list(historial or [])
    messages.append({"role": "user", "content": pregunta})
    traza = []
    for _ in range(8):
        resp = client.chat.completions.create(
            model=MODEL, max_tokens=1024, tools=spec, messages=messages,
        )
        choice = resp.choices[0]
        if choice.finish_reason == "tool_calls":
            messages.append(choice.message)
            for tc in choice.message.tool_calls:
                args = json.loads(tc.function.arguments)
                out = tools.ejecutar(ctx, tc.function.name, args)
                traza.append({"herramienta": tc.function.name, "args": args, "resultado": out})
                messages.append({"role": "tool", "tool_call_id": tc.id,
                                 "content": json.dumps(out, ensure_ascii=False, default=str)})
            continue
        return choice.message.content or "", traza
    return "No pude completar la respuesta (demasiados pasos).", traza


def responder(ctx, pregunta: str, historial=None):
    """Orquesta: elige especialista y corre su loop. Devuelve (texto, traza, especialista)."""
    if OpenAI is None:
        return ("Falta instalar el paquete 'openai' (pip install openai).", [], None)
    if not os.environ.get("OPENAI_API_KEY"):
        esp = _ruta_keywords(pregunta)
        return (f"Falta OPENAI_API_KEY. (La pregunta correspondería al especialista "
                f"«{ESPECIALISTAS[esp]['nombre']}».)", [], esp)

    client = OpenAI()
    especialista = elegir_especialista(client, pregunta)
    texto, traza = _loop(client, ctx, especialista, pregunta, historial)
    return texto, traza, especialista
