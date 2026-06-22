"""
Router de intención: recibe la pregunta del usuario en lenguaje natural y
decide, vía function-calling nativo de Claude (tool use), qué función de
config/tools.yaml llamar y con qué parámetros.

El LLM en este módulo NO calcula nada — solo enruta. El cálculo real ocurre
en app/calculations.py con los parámetros que este módulo extrae.

IMPLEMENTAR:
  1. Cargar config/tools.yaml y convertir cada función declarada al formato
     de "tools" que espera la API de Anthropic (name, description,
     input_schema).
  2. Cargar config/ontologia.yaml y pasarlo como contexto en el system
     prompt para que el LLM resuelva términos coloquiales ("carguío") a
     valores reales de columna.
  3. Llamar a la API de Anthropic con tool_choice apropiado, recibir la
     tool call elegida, y devolver (nombre_funcion, parametros) para que
     el caller (app/main.py) invoque la función real en calculations.py.

Ver AGENT_BRIEF.md §2 y §7 (Fase 1) para el contexto de por qué este paso
no usa MCP todavía.
"""

from typing import Any


def elegir_funcion(pregunta_usuario: str) -> tuple[str, dict[str, Any]]:
    """
    Devuelve (nombre_funcion, parametros) según config/tools.yaml.

    TODO: implementar.
    """
    raise NotImplementedError
