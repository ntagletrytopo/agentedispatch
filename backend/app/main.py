"""
Entrypoint FastAPI. Expone un único endpoint /chat que orquesta:
  pregunta usuario -> router.elegir_funcion -> calculations.<funcion> ->
  redactor.redactar_respuesta -> respuesta al cliente (streaming SSE).

IMPLEMENTAR:
  - Cargar los DataFrames una vez al boot (app/data_loader.load_data()),
    guardarlos en el estado de la app (no recargar por request).
  - POST /chat: recibe {"pregunta": str, "rol": str opcional}, ejecuta el
    flujo de 3 pasos, devuelve streaming de la respuesta del redactor.
  - Manejar el caso donde router.elegir_funcion no encuentra una función
    adecuada: responder explícitamente "no tengo una función para
    responder esto" en vez de forzar una respuesta.
  - CORS abierto para desarrollo local / Replit (ajustar en producción).
"""

from fastapi import FastAPI

app = FastAPI(title="Asistente de despacho — prototipo")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


# TODO: endpoint POST /chat
