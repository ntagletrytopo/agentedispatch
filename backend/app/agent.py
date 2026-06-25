"""
agent.py — Compatibilidad. La orquestación real vive en app/agents.py
(equipo de agentes especialistas, sin roles). Este módulo solo re-expone
`responder` para no romper imports antiguos.
"""
from app import agents


def responder(ctx, mensaje: str, historial=None):
    """Delega en el orquestador de especialistas. Devuelve (texto, traza)."""
    texto, traza, _esp = agents.responder(ctx, mensaje, historial)
    return texto, traza
