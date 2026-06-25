"""
graph.py — Capa ontológica (grafo de propiedades en Kuzu, Cypher embebido).

La ONTOLOGÍA (clases y relaciones) se declara como esquema de Kuzu. Las
instancias se cargan desde DuckDB. Kuzu es embebido y habla Cypher, así que
migrar a Neo4j más adelante es casi copiar-pegar las consultas.

Ontología:
  (Ciclo)-[:EJECUTADO_POR]->(Equipo)        (Ciclo)-[:CARGADO_POR]->(Equipo)
  (Ciclo)-[:DESTINO]->(Ubicacion)           (Ciclo)-[:MATERIAL]->(Material)
  (Ciclo)-[:EN_TURNO]->(Turno)              (Turno)-[:OPERADO_POR]->(Grupo)
  (Estado)-[:DE_EQUIPO]->(Equipo)           (Estado)-[:EN_TURNO]->(Turno)
  (Estado)-[:POR_RAZON]->(Razon)
"""
import tempfile, os
import kuzu

CARGUIO = ['Pala', 'Excavadora', 'Carg.Fr.apoyo']

SCHEMA = [
    "CREATE NODE TABLE Equipo(id STRING, unidad STRING, PRIMARY KEY(id))",
    "CREATE NODE TABLE Turno(nombre STRING, crew STRING, PRIMARY KEY(nombre))",
    "CREATE NODE TABLE Grupo(nombre STRING, PRIMARY KEY(nombre))",
    "CREATE NODE TABLE Ubicacion(nombre STRING, tipo STRING, PRIMARY KEY(nombre))",
    "CREATE NODE TABLE Material(nombre STRING, isore INT64, PRIMARY KEY(nombre))",
    "CREATE NODE TABLE Razon(nombre STRING, categoria STRING, PRIMARY KEY(nombre))",
    "CREATE NODE TABLE Ciclo(id STRING, tons DOUBLE, isore INT64, cola_descarga DOUBLE, PRIMARY KEY(id))",
    "CREATE NODE TABLE Estado(id STRING, status STRING, category STRING, duration INT64, PRIMARY KEY(id))",
    "CREATE REL TABLE EJECUTADO_POR(FROM Ciclo TO Equipo)",
    "CREATE REL TABLE CARGADO_POR(FROM Ciclo TO Equipo)",
    "CREATE REL TABLE DESTINO(FROM Ciclo TO Ubicacion)",
    "CREATE REL TABLE TIENE_MATERIAL(FROM Ciclo TO Material)",
    "CREATE REL TABLE C_EN_TURNO(FROM Ciclo TO Turno)",
    "CREATE REL TABLE OPERADO_POR(FROM Turno TO Grupo)",
    "CREATE REL TABLE DE_EQUIPO(FROM Estado TO Equipo)",
    "CREATE REL TABLE E_EN_TURNO(FROM Estado TO Turno)",
    "CREATE REL TABLE POR_RAZON(FROM Estado TO Razon)",
]

# (nombre_kuzu, SQL_duckdb que produce las columnas en el orden esperado)
NODE_EXTRACTS = {
    "Equipo":   "SELECT equipment AS id, any_value(unit) AS unidad FROM states GROUP BY equipment",
    "Turno":    "SELECT fullshiftname AS nombre, any_value(crew) AS crew FROM loads GROUP BY fullshiftname",
    "Grupo":    "SELECT DISTINCT crew AS nombre FROM states WHERE crew IS NOT NULL",
    "Ubicacion":"SELECT nombre, any_value(tipo) AS tipo FROM ("
                "  SELECT DISTINCT loadlocation AS nombre, 'Frente' AS tipo FROM ciclos WHERE loadlocation IS NOT NULL"
                "  UNION ALL SELECT DISTINCT dest AS nombre, dest_unit AS tipo FROM ciclos WHERE dest IS NOT NULL"
                ") GROUP BY nombre",
    "Material": "SELECT materialtype AS nombre, any_value(isore)::BIGINT AS isore FROM ciclos GROUP BY materialtype",
    "Razon":    "SELECT coalesce(reason,'Sin razon') AS nombre, any_value(category) AS categoria FROM states GROUP BY coalesce(reason,'Sin razon')",
    "Ciclo":    "SELECT load_id::VARCHAR AS id, tons::DOUBLE, isore::BIGINT, cola_descarga::DOUBLE FROM ciclos",
    "Estado":   "SELECT id::VARCHAR AS id, status, category, duration::BIGINT FROM states",
}

# rel -> SQL con (from_pk, to_pk) garantizando integridad por INNER JOIN a nodos
REL_EXTRACTS = {
    "EJECUTADO_POR": "SELECT c.load_id::VARCHAR, c.truck FROM ciclos c JOIN (SELECT DISTINCT equipment FROM states) e ON c.truck=e.equipment",
    "CARGADO_POR":   "SELECT c.load_id::VARCHAR, c.excav FROM ciclos c JOIN (SELECT DISTINCT equipment FROM states) e ON c.excav=e.equipment",
    "DESTINO":       "SELECT load_id::VARCHAR, dest FROM ciclos WHERE dest IS NOT NULL",
    "TIENE_MATERIAL": "SELECT load_id::VARCHAR, materialtype FROM ciclos WHERE materialtype IS NOT NULL",
    "C_EN_TURNO":    "SELECT load_id::VARCHAR, fullshiftname FROM ciclos WHERE fullshiftname IS NOT NULL",
    "OPERADO_POR":   "SELECT DISTINCT fullshiftname, crew FROM loads WHERE crew IS NOT NULL",
    "DE_EQUIPO":     "SELECT id::VARCHAR, equipment FROM states",
    "E_EN_TURNO":    "SELECT s.id::VARCHAR, s.fullshiftname FROM states s JOIN (SELECT DISTINCT fullshiftname FROM loads) t ON s.fullshiftname=t.fullshiftname",
    "POR_RAZON":     "SELECT id::VARCHAR, coalesce(reason,'Sin razon') FROM states",
}


def build_graph(duckcon) -> kuzu.Connection:
    tmp = tempfile.mkdtemp(prefix="kuzu_")
    pq = os.path.join(tmp, "pq"); os.makedirs(pq, exist_ok=True)
    db = kuzu.Database(os.path.join(tmp, "db"))
    g = kuzu.Connection(db)
    for ddl in SCHEMA:
        g.execute(ddl)
    # nodos
    for name, sql in NODE_EXTRACTS.items():
        p = os.path.join(pq, f"{name}.parquet")
        duckcon.execute(f"COPY ({sql}) TO '{p}' (FORMAT PARQUET)")
        g.execute(f"COPY {name} FROM '{p.replace(chr(92), '/')}'")
    # relaciones
    for name, sql in REL_EXTRACTS.items():
        p = os.path.join(pq, f"r_{name}.parquet")
        duckcon.execute(f"COPY ({sql}) TO '{p}' (FORMAT PARQUET)")
        g.execute(f"COPY {name} FROM '{p.replace(chr(92), '/')}'")
    return g


def causa_raiz(g, turno: str) -> dict:
    """Diagnóstico multi-salto sobre el grafo para un turno dado."""
    carg = "['" + "','".join(CARGUIO + ['Camion']) + "']"

    demoras = g.execute(f"""
        MATCH (e:Estado)-[:POR_RAZON]->(r:Razon),
              (e)-[:DE_EQUIPO]->(q:Equipo),
              (e)-[:E_EN_TURNO]->(t:Turno {{nombre: $turno}})
        WHERE e.status = 'Demora' AND q.unidad IN {carg}
        RETURN r.nombre AS razon, q.unidad AS unidad,
               round(sum(e.duration)/3600.0, 2) AS horas
        ORDER BY horas DESC LIMIT 8
    """, {"turno": turno}).get_as_df().to_dict(orient="records")

    mant = g.execute(f"""
        MATCH (e:Estado)-[:DE_EQUIPO]->(q:Equipo),
              (e)-[:E_EN_TURNO]->(t:Turno {{nombre: $turno}})
        WHERE e.status = 'Mantencion' AND q.unidad IN ['Pala','Excavadora']
        RETURN q.id AS equipo, round(sum(e.duration)/3600.0, 2) AS horas
        ORDER BY horas DESC LIMIT 5
    """, {"turno": turno}).get_as_df().to_dict(orient="records")

    cola = g.execute("""
        MATCH (c:Ciclo)-[:DESTINO]->(u:Ubicacion),
              (c)-[:C_EN_TURNO]->(t:Turno {nombre: $turno})
        WHERE u.tipo = 'Chancado'
        RETURN round(avg(c.cola_descarga)/60.0, 2) AS cola_min, count(*) AS viajes
    """, {"turno": turno}).get_as_df().to_dict(orient="records")

    return {"turno": turno, "demoras_por_razon": demoras,
            "mantencion_carguio": mant, "cola_chancado": cola}
