"""
db.py — Capa de datos (DuckDB in-process sobre las 3 CSV).

Crea las tablas base y la vista `ciclos` (loads ⋈ dumps).
DuckDB es embebido: cero infraestructura. El día que migres a un
warehouse real, solo cambias esta capa; lo de arriba no se entera.
"""
from pathlib import Path
import duckdb

DATA = Path(__file__).resolve().parent.parent / "data"

# Llave de ciclo validada sobre los datos reales:
#   loads.nextshiftdumpid = dumps.id   (3860/3962 ciclos, mismo camión,
#   descarga posterior a la carga).
CICLOS_SQL = """
CREATE OR REPLACE VIEW ciclos AS
SELECT
    l.id                         AS load_id,
    d.id                         AS dump_id,
    l.fullshiftname,
    l.shiftname,
    l.crew,
    l.truck,
    l.excav,
    l.materialtype,
    l.isore,
    l.iswaste,
    l.tons,
    l.loadlocation,
    l.region,
    l.pit,
    d.dumplocation               AS dest,
    d.dumplocationunit           AS dest_unit,     -- Chancado / Botadero / Stock
    l.fulltimestamp,
    d.dumpingtimestamp,
    -- componentes del ciclo (segundos)
    l.emptytravelduration,
    l.queuetime                  AS queue_pala,
    l.spottime,
    l.loadingtime,
    d.fulltravelduration,
    d.queuetime                  AS cola_descarga,
    d.dumpingtime
FROM loads l
JOIN dumps d ON l.nextshiftdumpid = d.id
"""

def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(f"CREATE OR REPLACE TABLE loads  AS SELECT * FROM read_csv_auto('{DATA/'df_loads.csv'}')")
    con.execute(f"CREATE OR REPLACE TABLE dumps  AS SELECT * FROM read_csv_auto('{DATA/'df_dumps.csv'}')")
    con.execute(f"CREATE OR REPLACE TABLE states AS SELECT * FROM read_csv_auto('{DATA/'df_states.csv'}')")
    con.execute(CICLOS_SQL)
    return con

def now_ts(con) -> str:
    """'Ahora' del prototipo = máximo timestamp observado en los datos."""
    return str(con.execute("SELECT max(currenttime) FROM states").fetchone()[0])

if __name__ == "__main__":
    con = connect()
    print("loads :", con.execute("SELECT count(*) FROM loads").fetchone()[0])
    print("dumps :", con.execute("SELECT count(*) FROM dumps").fetchone()[0])
    print("states:", con.execute("SELECT count(*) FROM states").fetchone()[0])
    print("ciclos:", con.execute("SELECT count(*) FROM ciclos").fetchone()[0])
    print("ahora :", now_ts(con))
