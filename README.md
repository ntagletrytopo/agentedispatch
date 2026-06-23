# Asistente de Despacho — MVP

Asistente conversacional para **jefe de turno, superintendente y gerente** de una
mina de rajo abierto. Responde preguntas operativas ("¿qué utilización tiene el
carguío las últimas 2 horas?", "¿qué afectó el envío mina el último turno?")
accediendo a fuentes gobernadas, con respuestas ejecutivas y **explicables**.

Construido sobre dos capas que escalan:

- **Capa semántica** (`config/semantic_layer.yaml` → DuckDB): define cada KPI una
  sola vez. El agente consulta métricas por nombre; nunca escribe SQL.
- **Capa ontológica** (grafo de propiedades en Kuzu, Cypher): clases y relaciones
  tipadas. Habilita el diagnóstico de causa raíz multi-salto y es la ruta de
  migración a Neo4j.

## Arquitectura

```
React (chat + rol)
   │  POST /chat
FastAPI
   │
Agente (LLM, tool-calling, rol-aware, explicable)
   │            │                    │
listar_       consultar_         diagnostico_
metricas      metrica            causa_raiz
   │            │                    │
   │      Capa semántica         Grafo (Kuzu/Cypher)
   │            │                    │
   └────────  DuckDB  ────────────────┘
        loads · dumps · states · vista ciclos
                  ▲
        df_loads · df_dumps · df_states (CSV)
```

Las métricas van por la capa semántica (consistencia); los "¿por qué?" recorren el
grafo (causa raíz). Es exactamente el diseño Fase 1 + Fase 2; falta solo el vector
store (Fase 3) para cruzar con reportes de turno en texto.

## Componentes

| Archivo | Rol |
|---|---|
| `app/db.py` | Carga CSV → DuckDB y crea la vista `ciclos` (loads ⋈ dumps por `nextshiftdumpid`). |
| `config/semantic_layer.yaml` | Definición gobernada de KPIs y dimensiones. |
| `app/semantic.py` | Compila métrica + cortes + ventana → SQL DuckDB. |
| `app/timewin.py` | Resuelve "últimas N h", "último turno", "turno actual". |
| `app/graph.py` | Construye el grafo ontológico en Kuzu + consultas de causa raíz. |
| `app/tools.py` | Herramientas del agente (envuelven semántica y grafo). |
| `app/agent.py` | Loop de tool-calling con la API de Claude, consciente del rol. |
| `app/main.py` | FastAPI: `/chat`, `/health`, `/metricas`. |
| `frontend/` | UI React (chat, selector de rol, traza de fuente). |

## Cómo correr

### Backend
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...        # tu key
uvicorn app.main:app --reload --port 8000
```
Prueba sin UI: `curl localhost:8000/metricas` o abre `http://localhost:8000/docs`.

### Frontend
```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

## El "ahora" del prototipo

Los datos llegan hasta **2026-06-22 13:29**, así que el sistema usa ese máximo como
"ahora". Por eso "últimas 2 horas" y "último turno" tienen sentido sobre la muestra.
Con datos en vivo, basta cambiar `now_ts()` en `db.py` por el reloj real.

## Cómo escalar

1. **Datos reales** — reemplaza `db.connect()` por una conexión a tu warehouse
   (DuckDB → Snowflake/Databricks/Postgres). El resto no cambia. Para datos en vivo,
   ingesta CDC al warehouse y refresca el grafo por turno.
2. **Migrar el grafo a Neo4j** — las consultas Cypher de `graph.py` se mueven casi
   tal cual; cambia el conector.
3. **Migrar la capa semántica a dbt/Cube** — `semantic_layer.yaml` es el mapa: las
   métricas pasan a MetricFlow/Cube y se exponen por MCP.
4. **Fase 3: vector store** — agrega reportes de turno como una herramienta más
   (`buscar_reportes`) sin tocar lo existente. El agente la ruteará igual.

## Notas

- El agente nunca inventa cifras: todo número proviene de una herramienta y la UI
  muestra la traza (qué se consultó). Esto es clave para la confianza de un
  superintendente o gerente.
- Las fórmulas de utilización/disponibilidad están en el YAML y son ajustables a la
  definición exacta de tu operación.
