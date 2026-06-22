# Asistente de despacho — prototipo conversacional

Asistente conversacional para jefe de turno, superintendente y gerente, que responde
preguntas operacionales en lenguaje natural ("¿qué utilización tiene el carguío las
últimas 2 horas?") accediendo a datos reales de operación mina, y entrega una
respuesta clara y ejecutiva — no un dashboard, no una tabla cruda.

> Para el contexto completo de arquitectura y las decisiones de diseño, ver
> [`AGENT_BRIEF.md`](./AGENT_BRIEF.md). Ese archivo es la fuente de verdad para
> cualquier desarrollo (humano o agente) sobre este repo.

## Qué es esto (y qué no es)

- **Es** un prototipo funcional conectado a 3 tablas CSV reales de operación
  (estados de equipo, ciclos de carguío, ciclos de transporte/descarga).
- **No es** un dashboard de BI. No hay gráficos como entregable principal — el
  entregable es texto ejecutivo con cifras exactas y trazables.
- **Está diseñado para escalar**: el contrato entre capas (cálculo → redacción)
  no cambia cuando la fuente de datos pase de CSV a una base de datos real, y
  el catálogo de funciones (`tools.yaml`) no cambia cuando el transporte pase
  de function-calling nativo a un servidor MCP real.

## Estructura del repo

```
.
├── AGENT_BRIEF.md           ← leer primero. Contexto completo para desarrollo.
├── backend/
│   ├── app/                 ← FastAPI: endpoint /chat, router, capa de cálculo, redactor
│   ├── config/
│   │   ├── tools.yaml        ← catálogo de funciones de cálculo (qué puede calcular el sistema)
│   │   └── ontologia.yaml    ← vocabulario del dominio (sinónimos, mapeos)
│   ├── data/                 ← los 3 CSV del prototipo
│   └── tests/                ← tests de las funciones de cálculo contra los CSV reales
├── frontend/                 ← React: chat UI
└── docs/
    └── preguntas_validacion.md  ← preguntas reales que el sistema debe responder bien
```

## Cómo correrlo (una vez desarrollado)

```bash
# Backend
cd backend
cp .env.example .env        # completar ANTHROPIC_API_KEY
pip install -r requirements.txt
uvicorn app.main:app --reload

# Frontend
cd frontend
npm install
npm run dev
```

## Estado del proyecto

- [ ] Capa de cálculo (`backend/app/calculations.py`) sobre las 3 tablas
- [ ] Router de intención (function-calling nativo, ver `AGENT_BRIEF.md` → Fase 1)
- [ ] Redactor ejecutivo
- [ ] Endpoint `/chat` con streaming
- [ ] Frontend de chat mínimo
- [ ] Tests contra `docs/preguntas_validacion.md`
