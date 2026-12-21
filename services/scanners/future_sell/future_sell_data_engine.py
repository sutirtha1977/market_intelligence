
# services/scanners/future_sell/future_sell_data_engine.py

import pandas as pd

from config.db_config import ASSET_TABLE_CONFIG
from database.connection import get_engine
from services.scanners.common.scanner_data_columns import (
    SCANNER_SIGNAL_COLUMNS_SQL,
)


TIMEFRAME = "1wk"


# --------------------------------------------------------------------------
def data_engine(
    asset_type: str,
    start_date: str,
    end_date: str
) -> pd.DataFrame:

    tables = ASSET_TABLE_CONFIG[asset_type]

    symbol_table = tables["symbol"]
    price_table = tables["price"]
    indicator_table = tables["indicator"]

    info_table = f"{symbol_table}_info"

    engine = get_engine()

    # --------------------------------------------------
    # WEEKLY HISTORY QUERY
    # --------------------------------------------------

    sql = f"""
    WITH weekly_history AS (

        SELECT
            {SCANNER_SIGNAL_COLUMNS_SQL},

            -- ------------------------------------------
            -- PREVIOUS WEEK INDICATORS
            -- ------------------------------------------

            LAG(i.rsi_9, 1) OVER (
                PARTITION BY i.symbol_id, i.timeframe
                ORDER BY i.date
            ) AS prev_rsi_9,

            LAG(i.wma_rsi_9_21, 1) OVER (
                PARTITION BY i.symbol_id, i.timeframe
                ORDER BY i.date
            ) AS prev_wma_rsi_9_21,

            -- ------------------------------------------
            -- WEEKLY PRICE RANGE
            -- ------------------------------------------

            ROUND(
                (
                    (
                        (p.high - p.low)
                        / NULLIF(p.low, 0)
                    ) * 100
                )::numeric,
                2
            ) AS signal_range_pct

        FROM {symbol_table} s

        JOIN {indicator_table} i
            ON s.symbol_id = i.symbol_id

        JOIN {price_table} p
            ON i.symbol_id = p.symbol_id
           AND i.timeframe = p.timeframe
           AND i.date = p.date

        LEFT JOIN {info_table} si
            ON si.symbol_id = s.symbol_id

        WHERE s.is_future = TRUE
          AND i.timeframe = '{TIMEFRAME}'
          AND i.date BETWEEN %(start)s AND %(end)s
    )

    SELECT *
    FROM weekly_history
    ORDER BY signal_date, symbol;
    """

    # --------------------------------------------------
    # EXECUTE QUERY
    # --------------------------------------------------

    df = pd.read_sql(
        sql,
        engine,
        params={
            "start": start_date,
            "end": end_date
        }
    )

    # --------------------------------------------------
    # SAFETY GUARD
    # --------------------------------------------------

    if df is None or df.empty:
        return pd.DataFrame()

    return df


# --------------------------------------------------------------------------
