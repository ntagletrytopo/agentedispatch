"""
Carga las 3 tablas CSV a memoria una vez (al boot del proceso, no en cada
request). En la Fase 2 (ver AGENT_BRIEF.md §7), este módulo es el único
punto que cambia para apuntar a una base de datos real en vez de CSV —
el resto de la app no debería conocer la diferencia.

IMPLEMENTAR: función load_data() que lee los 3 CSV de backend/data/ y
devuelve un dict {"df_states": ..., "df_dumps": ..., "df_loads": ...}.

Consideraciones:
  - Parsear las columnas de timestamp con pd.to_datetime al cargar, no en
    cada función de cálculo.
  - "ventana_horas" en las funciones de calculations.py se calcula contra
    el máximo timestamp disponible en la tabla correspondiente, NO contra
    datetime.now() — los CSV son un snapshot fijo, no datos en vivo.
"""

import pandas as pd

DATA_DIR = "backend/data"


def load_data() -> dict[str, pd.DataFrame]:
    """TODO: implementar."""
    raise NotImplementedError
