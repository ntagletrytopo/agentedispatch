# AGENT_BRIEF — Asistente de despacho conversacional

Este documento es la fuente de verdad para desarrollar este proyecto. Léelo
completo antes de escribir código. Si algo en el código contradice este
brief, el brief manda — actualízalo explícitamente si una decisión cambia.

## 1. Qué construye este sistema

Un asistente conversacional que responde preguntas operacionales de mina en
lenguaje natural, dirigido a tres roles: jefe de turno, superintendente,
gerente. Ejemplos reales de preguntas objetivo (ver lista completa en
`docs/preguntas_validacion.md`):

- "¿Qué utilización tiene el carguío en las últimas 2 horas?"
- "¿Qué afectó el envío mina el último turno?"
- "¿Cuántas toneladas se movieron hoy por tipo de material?"

La respuesta debe ser **ejecutiva**: una o dos frases con la cifra exacta, el
período, y la causa principal si aplica — no una tabla, no un dashboard.

## 2. Principio de diseño no negociable

**El LLM nunca calcula sobre datos crudos.** El flujo siempre tiene dos pasos
separados:

1. **Cálculo determinístico** (Python/pandas, sin LLM) — funciones puras que
   leen las tablas y devuelven un JSON con la cifra exacta.
2. **Redacción** (LLM) — toma ese JSON ya calculado y lo convierte en prosa
   ejecutiva. El LLM **redacta, no calcula**.

Motivo: un LLM sumando duraciones o tonelajes a mano sobre miles de filas
alucina silenciosamente, y en este dominio una cifra equivocada es una
decisión operacional mal informada. Separar los pasos hace que cada número
que el sistema entrega sea trazable a una función testeada.

Antes de cada cálculo, hay un paso de **routing de intención**: el LLM
recibe la pregunta del usuario y decide qué función del catálogo
(`config/tools.yaml`) llamar y con qué parámetros, vía function-calling
nativo del proveedor de LLM (tool use de Claude o functions de OpenAI). El
LLM no escribe SQL ni código arbitrario — elige de un catálogo cerrado.

## 3. Contrato fijo entre capas

Toda función de cálculo, sin excepción, devuelve este shape:

```json
{
  "valor": 71.3,
  "unidad": "%",
  "periodo": {"inicio": "2026-06-22T06:00:00", "fin": "2026-06-22T08:00:00"},
  "n_eventos": 142,
  "equipos_incluidos": ["CA100", "CA102", "..."],
  "fuente_tabla": "df_states",
  "desagregacion": {"reason": {"Equipos en Produccion": 4249, "...": "..."}}
}
```

`desagregacion` es opcional y solo aparece cuando la pregunta implica causas
("¿qué afectó...?"). Este contrato no cambia cuando la fuente de datos pase
de CSV a una base de datos real — solo cambia la implementación interna de
cada función.

## 4. Las 3 tablas fuente (prototipo)

Ubicadas en `backend/data/`. Mismo timestamp de carga, ~3 días de datos
reales de Minera Los Pelambres.

### `df_states.csv` (~10.3k filas)
Estados de equipo a lo largo del tiempo. Columnas clave:
`equipment`, `eqmttype`, `crew`, `shiftdate`, `category`, `reason`,
`duration` (segundos), `status`, `moment`/`currenttime` (timestamps).

- `status` ∈ {Mantencion, Efectivo, Demora, Reserva}
- `category` ∈ {Efectivo, Demora Nprog, Demora Prog, Reserva, Mant Nprog,
  Mant Prog, Perdida Operacional, No Programado Para Producir, No
  Controlable}
- Esta es la tabla fuente para **utilización, disponibilidad, causas de
  demora**.

### `df_dumps.csv` (~3.9k filas)
Ciclos de descarga (camión llega a botadero/chancado/stock y descarga).
Columnas clave: `truck`, `excav`, `dumplocation`, `materialtype`, `tons`,
`queuetime`, `spottime`, `dumpingtime`, timestamps de ciclo completo.

### `df_loads.csv` (~4k filas)
Ciclos de carguío (camión es cargado por una pala/excavadora). Columnas
clave: `truck`, `excav`, `loadlocation` (Stock/Disparo), `materialtype`,
`tons`, `queuetime`, `spottime`, `loadingtime`.

`df_loads` y `df_dumps` se pueden joinear por `truck` + ventana temporal
para reconstruir el ciclo completo carguío → transporte → descarga. Esta es
la fuente para **producción, tonelaje, tiempos de ciclo**.

## 5. Catálogo de funciones — ver `config/tools.yaml`

El YAML es la fuente de verdad de qué puede calcular el sistema. Cada
función ahí declarada debe tener una implementación Python correspondiente
en `backend/app/calculations.py` con el mismo nombre y firma. No agregues
funciones de cálculo que no estén primero declaradas en el YAML.

## 6. Vocabulario del dominio — ver `config/ontologia.yaml`

Resuelve el problema de que el usuario diga "carguío" y el sistema sepa que
eso mapea a ciertos `eqmttype` o a la tabla `df_loads`. **Este archivo tiene
valores reales extraídos de los datos pero los mapeos semánticos finales
deben ser validados por el usuario de negocio antes de confiar en ellos en
producción** — no asumas que un mapeo propuesto aquí es correcto sin
confirmarlo.

## 7. Arquitectura por fases (no construir todo de una vez)

**Fase 1 — prototipo (este repo, ahora):**
Function-calling nativo del LLM como router (sin MCP, sin grafo de
orquestación). Un único endpoint `/chat`. Datos en CSV cargados en memoria
con pandas al boot. Esto es deliberado — ver sección 8.

**Fase 2 — escalado (no implementar todavía, solo no bloquear el camino):**
- Envolver las funciones de `calculations.py` en un servidor MCP real
  (mismo contrato de entrada/salida).
- Reemplazar el router simple por un grafo de orquestación (LangGraph) si
  aparecen flujos con ciclos (ej. la primera tool call no trajo todo lo
  necesario y hay que replanificar).
- Reemplazar la fuente CSV por conexión real a base de datos / Databricks.

No construyas para la Fase 2 ahora. Sí evita decisiones que la bloqueen
(de ahí el contrato fijo de la sección 3).

## 8. Por qué la Fase 1 es deliberadamente simple

3 días de datos, ~10k/4k/4k filas — cabe todo en memoria. No hay necesidad
de base de datos, vector store, ni orquestación compleja para demostrar que
el sistema funciona. Construir esas piezas ahora sería sobre-ingeniería que
no aporta a la validación del concepto.

## 9. Stack técnico

- **Backend**: Python, FastAPI, pandas. LLM: Anthropic Claude (function
  calling / tool use nativo) — ver `backend/.env.example` para la variable
  de entorno requerida.
- **Frontend**: React, fetch con streaming (SSE) contra `/chat`.
- **Tests**: pytest sobre `backend/app/calculations.py`, usando los CSV
  reales en `backend/data/` como fixtures — no mockear los datos.

## 10. Definición de "hecho" para el prototipo

El sistema responde correctamente (cifra correcta + explicación coherente)
a todas las preguntas listadas en `docs/preguntas_validacion.md`. Antes de
considerar el prototipo completo, correr esa lista manualmente contra el
endpoint `/chat` y verificar cada cifra contra un cálculo independiente en
un notebook/script de control.
