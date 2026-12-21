# services/scanners/chandelier_buy/chandelier_buy_data_engine.py

import pandas as pd

from config.db_config import ASSET_TABLE_CONFIG
from database.connection import get_engine
from services.scanners.common.scanner_data_columns import (
    SCANNER_SIGNAL_COLUMNS_SQL,
)


# --------------------------------------------------------------------------
def data_logic(
    asset_type: str,
    start_date: str,
    end_date: str,
) -> pd.DataFrame:

    tables = ASSET_TABLE_CONFIG[asset_type]

    symbol_table = tables["symbol"]
    price_table = tables["price"]
    indicator_table = tables["indicator"]

    info_table = f"{symbol_table}_info"

    engine = get_engine()

    # -----------------------------------------------------
    # WEEKLY DATA RETRIEVAL
    # -----------------------------------------------------

    query = f"""
        WITH weekly_data AS (

            SELECT
                {SCANNER_SIGNAL_COLUMNS_SQL}

            FROM {price_table} p

            JOIN {indicator_table} i
                ON i.symbol_id = p.symbol_id
               AND i.date = p.date
               AND i.timeframe = '1wk'

            JOIN {symbol_table} s
                ON s.symbol_id = p.symbol_id

            LEFT JOIN {info_table} si
                ON si.symbol_id = s.symbol_id

            WHERE p.timeframe = '1wk'

              AND p.date BETWEEN
                  CAST(%(start)s AS DATE) - INTERVAL '60 days'
                  AND CAST(%(end)s AS DATE)
        )

        -- -------------------------------------------------
        -- WEEKLY BB UPPER BREAKOUT + CE BUY
        -- -------------------------------------------------

        SELECT *

        FROM weekly_data

        WHERE signal_date BETWEEN
            CAST(%(start)s AS DATE)
            AND CAST(%(end)s AS DATE)

          -- -----------------------------------------------
          -- CONDITION 1: WEEKLY CLOSE ABOVE BB UPPER
          -- -----------------------------------------------

          AND signal_close IS NOT NULL
          AND signal_bb_upper IS NOT NULL

          AND signal_close > signal_bb_upper

          -- -----------------------------------------------
          -- CONDITION 2: CHANDELIER EXIT BUY SIGNAL
          -- -----------------------------------------------

          AND signal_ce_buy_signal IS TRUE

        ORDER BY signal_date, symbol
    """

    # -----------------------------------------------------
    # EXECUTE QUERY
    # -----------------------------------------------------

    df = pd.read_sql(
        query,
        engine,
        params={
            "start": start_date,
            "end": end_date,
        },
    )

    # -----------------------------------------------------
    # SAFETY GUARD
    # -----------------------------------------------------

    if df is None or df.empty:
        return pd.DataFrame()

    return df


# --------------------------------------------------------------------------