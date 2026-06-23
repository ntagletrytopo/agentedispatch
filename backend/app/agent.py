"""
agent.py — Agente orquestador (LLM con tool-calling, OpenAI).

El modelo interpreta la pregunta, elige herramientas, las ejecuta y redacta
una respuesta ejecutiva. NUNCA inventa cifras: todo número viene de una
herramienta. Es consciente del rol y explica de dónde sale el dato.
"""
import os, json
from app import tools

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o")

ROLES = {
    "jefe_turno": "Eres asistente del JEFE DE TURNO. Respuesta operativa, directa y accionable, enfocada en lo que pasa ahora y qué hacer. Puedes dar detalle por equipo.",
    "superintendente": "Eres asistente del SUPERINTENDENTE. Enfoque en KPIs del turno, desvíos y comparaciones entre turnos/grupos. Tono analítico y conciso.",
    "gerente": "Eres asistente del GERENTE. Resumen ejecutivo de 2-3 frases: cumplimiento, tendencia y el principal driver. Sin tecnicismos.",
}

def system_prompt(rol: str, ahora: str) -> str:
    return f"""Eres el asistente de despacho de una mina de rajo abierto (cobre). Respondes preguntas operativas accediendo SOLO a las herramientas; nunca inventas números.

CONTEXTO DE DATOS:
- "Ahora" del sistema = {ahora} (los datos llegan hasta ese momento).
- Modelo de uso del tiempo (tabla de estados): status ∈ Efectivo, Demora, Reserva, Mantención.
  · Disponibilidad = tiempo no-mantención / tiempo total.
  · Utilización = tiempo operativo (Efectivo+Demora) / tiempo disponible.
- "Carguío" = palas/excavadoras (filtros: grupo_equipo='carguio'). "Transporte" = camiones.
- "Envío mina" = toneladas de MINERAL enviadas a chancado (alimenta planta).
- Turnos: A y B, 12 h. Grupos: G1, G2.

REGLAS:
- Para cifras usa consultar_metrica. Para "¿qué afectó...?" o causas usa diagnostico_causa_raiz.
- Si una ventana de turno está en curso, acláralo (datos parciales).
- Sé EXPLICABLE: menciona brevemente la métrica/fuente y el período. Cita números con unidad.
- Responde en español, claro y ejecutivo. {ROLES.get(rol, ROLES['superintendente'])}"""


def responder(ctx: tools.Contexto, mensaje: str, rol: str = "superintendente", historial=None):
    """Devuelve (texto_respuesta, traza_de_herramientas)."""
    if OpenAI is None:
        return ("Falta instalar el paquete 'openai' (pip install openai).", [])
    if not os.environ.get("OPENAI_API_KEY"):
        return ("Falta la variable de entorno OPENAI_API_KEY.", [])

    client = OpenAI()
    messages = [{"role": "system", "content": system_prompt(rol, ctx.now)}]
    messages += list(historial or [])
    messages.append({"role": "user", "content": mensaje})
    traza = []

    for _ in range(8):  # tope de vueltas de tool-use
        resp = client.chat.completions.create(
            model=MODEL,
            max_tokens=1024,
            tools=tools.TOOLS_SPEC,
            messages=messages,
        )
        choice = resp.choices[0]

        if choice.finish_reason == "tool_calls":
            messages.append(choice.message)
            for tc in choice.message.tool_calls:
                args = json.loads(tc.function.arguments)
                out = tools.ejecutar(ctx, tc.function.name, args)
                traza.append({"herramienta": tc.function.name, "args": args, "resultado": out})
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(out, ensure_ascii=False, default=str),
                })
            continue

        texto = choice.message.content or ""
        return texto, traza

    return ("No pude completar la respuesta (demasiados pasos).", traza)
