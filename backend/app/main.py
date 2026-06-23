"""
main.py — API FastAPI.

POST /chat       -> {pregunta, rol, historial?}  ->  {respuesta, traza}
GET  /health     -> estado y 'ahora' del sistema
GET  /metricas   -> catálogo de la capa semántica (debug)
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import os

from app import tools, agent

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
    rol: str = "superintendente"           # jefe_turno | superintendente | gerente
    historial: list | None = None


@app.get("/health")
def health():
    return {"ok": True, "ahora": CTX.now if CTX else None}


@app.get("/metricas")
def metricas():
    return tools.listar_metricas(CTX)


@app.post("/chat")
def chat(body: ChatIn):
    texto, traza = agent.responder(CTX, body.pregunta, body.rol, body.historial)
    return {"respuesta": texto, "traza": traza, "ahora": CTX.now}
