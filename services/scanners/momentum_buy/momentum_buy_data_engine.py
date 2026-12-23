# services/scanners/momentum_buy/momentum_buy_data_engine.py

import pandas as pd

from config.db_config import ASSET_TABLE_CONFIG
from database.connection import get_engine
from services.scanners.common.scanner_data_columns import (
    SCANNER_SIGNAL_COLUMNS_SQL,
)


# --------------------------------------------------------------------------
def data_engine(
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

    india_price_filter = ""

    if asset_type == "yahoo_india_equity":
        india_price_filter = "AND p.close >= 100"

    # ---------------------------------------------------------
    # OPTIMIZED WEEKLY SMA 20 CROSSOVER QUERY
    # ---------------------------------------------------------

    query = f"""
    SELECT
        {SCANNER_SIGNAL_COLUMNS_SQL},

        -- ---------------------------------------------
        -- PREVIOUS WEEK VALUES
        -- ---------------------------------------------

        prev.previous_close,
        prev.previous_sma_20,

        prev.previous_rsi_3,
        prev.previous_rsi_9,
        prev.previous_ema_rsi_9_3,
        prev.previous_wma_rsi_9_21

    FROM {price_table} p

    JOIN {indicator_table} i
        ON i.symbol_id = p.symbol_id
       AND i.date = p.date
       AND i.timeframe = '1wk'

    JOIN {symbol_table} s
        ON s.symbol_id = p.symbol_id

    LEFT JOIN {info_table} si
        ON si.symbol_id = s.symbol_id

    -- ---------------------------------------------
    -- FETCH IMMEDIATELY PREVIOUS WEEK
    -- ---------------------------------------------

    LEFT JOIN LATERAL (

        SELECT
            pp.close AS previous_close,

            pd.sma_20 AS previous_sma_20,

            pd.rsi_3 AS previous_rsi_3,
            pd.rsi_9 AS previous_rsi_9,
            pd.ema_rsi_9_3 AS previous_ema_rsi_9_3,
            pd.wma_rsi_9_21 AS previous_wma_rsi_9_21

        FROM {price_table} pp

        JOIN {indicator_table} pd
            ON pd.symbol_id = pp.symbol_id
           AND pd.date = pp.date
           AND pd.timeframe = '1wk'

        WHERE pp.symbol_id = p.symbol_id
          AND pp.timeframe = '1wk'
          AND pp.date < p.date

        ORDER BY pp.date DESC

        LIMIT 1

    ) prev ON TRUE

    -- ---------------------------------------------
    -- CURRENT WEEK FILTERS
    -- ---------------------------------------------

    WHERE p.timeframe = '1wk'

      AND p.date BETWEEN %(start)s AND %(end)s

      {india_price_filter}

      -- WEEKLY CLOSE ABOVE MOVING AVERAGES
      AND p.close >= i.sma_20
      AND p.close > i.sma_50
      AND p.close > i.sma_100
      AND p.close > i.sma_200

      -- PREVIOUS WEEK VALUES
      AND prev.previous_close IS NOT NULL
      AND prev.previous_sma_20 IS NOT NULL

      -- PREVIOUS WEEK CLOSE < PREVIOUS WEEK SMA 20
      -- AND prev.previous_close < prev.previous_sma_20

    ORDER BY p.date DESC, s.symbol;

    """

    # ---------------------------------------------------------
    # EXECUTE QUERY
    # ---------------------------------------------------------

    df = pd.read_sql(
        query,
        engine,
        params={
            "start": start_date,
            "end": end_date,
        },
    )

    # ---------------------------------------------------------
    # SAFETY GUARD
    # ---------------------------------------------------------

    if df is None or df.empty:
        return pd.DataFrame()

    return df


# --------------------------------------------------------------------------