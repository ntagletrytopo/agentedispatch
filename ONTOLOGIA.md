# Ontología — capa del grafo

La ontología se declara como esquema de Kuzu en `app/graph.py`. Las instancias se
cargan desde DuckDB. Esta es la T-box (vocabulario) del sistema.

## Clases (nodos)

| Clase | Atributos | Origen |
|---|---|---|
| `Equipo` | id, unidad (Pala/Camion/Chancador/…) | `states.equipment` |
| `Turno` | nombre, crew | `loads.fullshiftname` |
| `Grupo` | nombre (G1/G2) | `states.crew` |
| `Ubicacion` | nombre, tipo (Frente/Chancado/Botadero/Stock) | `loads.loadlocation`, `dumps.dumplocation` |
| `Material` | nombre, isore | `loads.materialtype` |
| `Razon` | nombre, categoria | `states.reason` / `states.category` |
| `Ciclo` | id, tons, isore, cola_descarga | vista `ciclos` (loads ⋈ dumps) |
| `Estado` | id, status, category, duration | `states` |

## Relaciones (aristas)

```
(Ciclo)  -[:EJECUTADO_POR]->  (Equipo)      camión que hace el viaje
(Ciclo)  -[:CARGADO_POR]->    (Equipo)      pala que lo carga
(Ciclo)  -[:DESTINO]->        (Ubicacion)   dónde descarga
(Ciclo)  -[:TIENE_MATERIAL]-> (Material)    qué transporta
(Ciclo)  -[:C_EN_TURNO]->     (Turno)
(Turno)  -[:OPERADO_POR]->    (Grupo)
(Estado) -[:DE_EQUIPO]->      (Equipo)
(Estado) -[:E_EN_TURNO]->     (Turno)
(Estado) -[:POR_RAZON]->      (Razon)       -[:DE_CATEGORIA implícita en atributo]
```

## Por qué grafo y no solo SQL

El diagnóstico de causa raíz es naturalmente un recorrido: *turno → estados de los
equipos de carguío/transporte → razones de demora*, o *ciclos → destino chancado →
cola*. En Cypher esas cadenas se leen como la pregunta de negocio. Ejemplo real
(`causa_raiz` en `graph.py`):

```cypher
MATCH (e:Estado)-[:POR_RAZON]->(r:Razon),
      (e)-[:DE_EQUIPO]->(q:Equipo),
      (e)-[:E_EN_TURNO]->(t:Turno {nombre: $turno})
WHERE e.status = 'Demora' AND q.unidad IN ['Pala','Excavadora','Camion']
RETURN r.nombre AS razon, q.unidad, sum(e.duration)/3600.0 AS horas
ORDER BY horas DESC
```

## Escala

El esquema y las consultas son Cypher estándar: migrar a Neo4j es cambiar el
conector. Para datos en vivo, el grafo se reconstruye por turno desde el warehouse
(barato: ~14k nodos en esta muestra). Cuando se sume el vector store (reportes de
turno), el agente cruzará la causa cuantitativa del grafo con la cualitativa del
texto.
