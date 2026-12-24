# services/scanners/weekly_long/weekly_long_data_engine.py

import pandas as pd

from config.db_config import ASSET_TABLE_CONFIG
from database.connection import get_engine
from services.scanners.common.scanner_data_columns import (
    SCANNER_SIGNAL_COLUMNS_SQL,
)

def weekly_long_data_engine(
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

    india_price_filter = ""

    if asset_type == "yahoo_india_equity":
        india_price_filter = "AND signal_close >= 100"

    sql = f"""
    WITH weekly_history AS (

        SELECT
            {SCANNER_SIGNAL_COLUMNS_SQL}

        FROM {price_table} p

        JOIN {indicator_table} i
            ON p.symbol_id = i.symbol_id
            AND p.date = i.date
            AND i.timeframe = '1wk'

        JOIN {symbol_table} s
            ON s.symbol_id = p.symbol_id

        LEFT JOIN {info_table} si
            ON si.symbol_id = s.symbol_id

        WHERE p.timeframe = '1wk'
          AND p.date BETWEEN %(start)s AND %(end)s
    ),

    weekly_with_lookbacks AS (

        SELECT
            wh.*,

            -- --------------------------------------------------
            -- PREVIOUS WEEK CLOSE
            -- --------------------------------------------------

            LAG(wh.signal_close, 1)
                OVER (
                    PARTITION BY wh.symbol_id
                    ORDER BY wh.signal_date
                ) AS close_1w_ago,

            -- --------------------------------------------------
            -- 2-WEEK SMA REFERENCE
            -- --------------------------------------------------

            LAG(wh.signal_sma_20, 2)
                OVER (
                    PARTITION BY wh.symbol_id
                    ORDER BY wh.signal_date
                ) AS sma_20_2w_ago,

            -- --------------------------------------------------
            -- ROLLING 4-WEEK LOW
            -- EXCLUDING CURRENT WEEK
            -- --------------------------------------------------

            MIN(wh.signal_low)
                OVER (
                    PARTITION BY wh.symbol_id
                    ORDER BY wh.signal_date
                    ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING
                ) AS min_low_4w_ago

        FROM weekly_history wh
    )

    SELECT *
    FROM weekly_with_lookbacks
    WHERE signal_close >= signal_sma_20
      AND signal_close > signal_sma_50
      AND signal_close > signal_sma_100
      AND signal_close > signal_sma_200
      {india_price_filter}

    ORDER BY signal_date, symbol;
    """

    df = pd.read_sql(
        sql,
        engine,
        params={
            "start": start_date,
            "end": end_date
        }
    )

    if df is None or df.empty:
        return pd.DataFrame()

    return df