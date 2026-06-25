"""
main.py — API FastAPI.

POST /chat          -> {pregunta, historial?}  ->  {respuesta, traza, especialista}
GET  /health        -> estado y 'ahora' del sistema
GET  /metricas      -> catálogo de la capa semántica (debug)
GET  /especialistas -> lista de agentes especialistas disponibles
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import math
import os

from app import tools, agents


def json_safe(o):
    """Vuelve un objeto serializable a JSON estricto: nan/inf -> None y
    convierte escalares de numpy/pandas a tipos nativos. Blindaje para que
    ninguna herramienta pueda tumbar la respuesta del /chat."""
    if isinstance(o, dict):
        return {k: json_safe(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [json_safe(v) for v in o]
    if hasattr(o, "item") and not isinstance(o, (str, bytes)):  # escalar numpy/pandas
        try:
            o = o.item()
        except Exception:
            return str(o)
    if isinstance(o, float):
        return None if (math.isnan(o) or math.isinf(o)) else o
    return o

app = FastAPI(title="Asistente de Despacho — MVP")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)

_static = os.path.join(os.path.dirname(__file__), "..", "static")
app.mount("/static", StaticFiles(directory=_static), name="static")


@app.get("/")
def index():
    return FileResponse(os.path.join(_static, "index.html"))

CTX = None  # se carga en el startup


@app.on_event("startup")
def _startup():
    global CTX
    CTX = tools.Contexto()   # carga CSV->DuckDB, capa semántica y grafo


class ChatIn(BaseModel):
    pregunta: str
    historial: list | None = None


@app.get("/health")
def health():
    return {"ok": True, "ahora": CTX.now if CTX else None}


@app.get("/metricas")
def metricas():
    return tools.listar_metricas(CTX)


@app.get("/especialistas")
def especialistas():
    return {"especialistas": [
        {"id": k, "nombre": v["nombre"], "descripcion": v["descripcion"]}
        for k, v in agents.ESPECIALISTAS.items()
    ]}


@app.post("/chat")
def chat(body: ChatIn):
    texto, traza, esp = agents.responder(CTX, body.pregunta, body.historial)
    nombre = agents.ESPECIALISTAS.get(esp, {}).get("nombre") if esp else None
    return json_safe({"respuesta": texto, "traza": traza, "ahora": CTX.now,
                      "especialista": esp, "especialista_nombre": nombre})
