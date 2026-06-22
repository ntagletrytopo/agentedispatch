"""
Redactor ejecutivo: toma el JSON ya calculado por app/calculations.py (ver
el contrato común en AGENT_BRIEF.md §3) y lo convierte en prosa ejecutiva
para jefe de turno / superintendente / gerente.

Este módulo NO recalcula nada ni accede a los DataFrames — solo recibe el
dict de resultado y redacta. Si el dict no trae un dato (ej. no hay
desagregacion), el redactor no debe inventarlo.

IMPLEMENTAR: prompt que tome el dict de resultado, lo presente al LLM como
contexto fijo (no editable, no recalculable), y pida una respuesta de 1-3
frases en tono ejecutivo, citando la cifra exacta y el período.
"""

from typing import Any


def redactar_respuesta(resultado_calculo: dict[str, Any], pregunta_original: str) -> str:
    """
    TODO: implementar.
    """
    raise NotImplementedError
