"""
Capa de cálculo determinística. SIN llamadas a LLM en este archivo.

Cada función:
  - Recibe los DataFrames ya cargados (inyectados, no leídos desde disco
    en cada llamada — ver app/data_loader.py).
  - Devuelve un dict que respeta el contrato común documentado en
    AGENT_BRIEF.md §3: valor, unidad, periodo, n_eventos,
    equipos_incluidos, fuente_tabla, desagregacion (opcional).
  - No imprime, no loggea resultados de negocio — solo retorna el dict.
  - Debe tener un test correspondiente en tests/test_calculations.py
    usando los CSV reales de backend/data/ como fixture.

IMPLEMENTAR: el cuerpo de cada función. Las firmas y el contrato de salida
ya están definidos — no cambiarlos sin actualizar también config/tools.yaml
y AGENT_BRIEF.md.
"""

import pandas as pd
from typing import Optional


def utilizacion(
    df_states: pd.DataFrame,
    eqmttype_filtro: Optional[list[str]] = None,
    ventana_horas: int = 2,
    crew: Optional[str] = None,
) -> dict:
    """
    % de utilización (tiempo en category == 'Efectivo' / tiempo total) en
    una ventana retroactiva desde el máximo timestamp disponible en la tabla.

    Ver config/tools.yaml -> functions.utilizacion para el detalle de
    parámetros y columnas usadas.

    TODO: implementar.
    """
    raise NotImplementedError


def causas_demora(
    df_states: pd.DataFrame,
    eqmttype_filtro: Optional[list[str]] = None,
    ventana_horas: int = 12,
    categoria_filtro: Optional[list[str]] = None,
    top_n: int = 5,
) -> dict:
    """
    Rankea causas de demora/pérdida (columna 'reason') por duración total
    acumulada, en una ventana de tiempo.

    Ver config/tools.yaml -> functions.causas_demora.

    TODO: implementar.
    """
    raise NotImplementedError


def tonelaje_movido(
    df_dumps: pd.DataFrame,
    ventana_horas: int = 12,
    materialtype_filtro: Optional[list[str]] = None,
    dumplocation_filtro: Optional[list[str]] = None,
) -> dict:
    """
    Suma de toneladas (columna 'tons') descargadas en una ventana de tiempo,
    opcionalmente filtrado por tipo de material o destino.

    Ver config/tools.yaml -> functions.tonelaje_movido.

    TODO: implementar.
    """
    raise NotImplementedError


def ciclo_carguio_transporte(
    df_loads: pd.DataFrame,
    df_dumps: pd.DataFrame,
    ventana_horas: int = 2,
    excav_filtro: Optional[list[str]] = None,
) -> dict:
    """
    Tiempos promedio de ciclo (cola, spotting, carga, descarga) cruzando
    df_loads y df_dumps por camión ('truck') y ventana temporal.

    Ver config/tools.yaml -> functions.ciclo_carguio_transporte.

    TODO: implementar. Definir explícitamente la estrategia de join
    (por ejemplo: emparejar cada fila de df_loads con la fila de df_dumps
    del mismo truck cuyo arrivetimestamp/dumpingtimestamp sea el siguiente
    en el tiempo) antes de escribir el código.
    """
    raise NotImplementedError
