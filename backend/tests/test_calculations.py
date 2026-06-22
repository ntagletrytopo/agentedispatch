"""
Tests de la capa de cálculo, usando los CSV reales de backend/data/ como
fixtures — NO mockear los datos. El objetivo es que cada función de
calculations.py sea verificable contra un cálculo independiente (ej. hecho
a mano en un notebook) antes de confiar en sus resultados.

IMPLEMENTAR: un test por función en calculations.py, como mínimo:
  - test_utilizacion_devuelve_contrato_esperado
  - test_utilizacion_filtra_por_eqmttype
  - test_causas_demora_top_n_respeta_limite
  - test_tonelaje_movido_suma_correcta (verificar contra
    df_dumps['tons'].sum() filtrado manualmente)
  - test_ciclo_carguio_transporte_join_no_duplica_filas
"""

import pandas as pd
import pytest

DATA_DIR = "backend/data"


@pytest.fixture(scope="module")
def df_states() -> pd.DataFrame:
    return pd.read_csv(f"{DATA_DIR}/df_states.csv")


@pytest.fixture(scope="module")
def df_dumps() -> pd.DataFrame:
    return pd.read_csv(f"{DATA_DIR}/df_dumps.csv")


@pytest.fixture(scope="module")
def df_loads() -> pd.DataFrame:
    return pd.read_csv(f"{DATA_DIR}/df_loads.csv")


def test_fixtures_cargan_datos_reales(df_states, df_dumps, df_loads):
    """Sanity check: confirma que los CSV existen y tienen filas."""
    assert len(df_states) > 0
    assert len(df_dumps) > 0
    assert len(df_loads) > 0


# TODO: agregar el resto de los tests listados arriba, una vez
# implementadas las funciones correspondientes en app/calculations.py.
