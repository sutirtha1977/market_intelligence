# services/scanners/scanner_weekly/weekly_data_engine.py

import pandas as pd

from config.db_config import ASSET_TABLE_CONFIG
from database.connection import get_engine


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

    engine = get_engine()

    # ----------------------------------------------------------------------
    # SQL QUERY
    # ----------------------------------------------------------------------

    sql = f"""
    WITH associated_indices AS (

        SELECT
            c.symbol_id,

            STRING_AGG(
                DISTINCT idx.name,
                ', ' ORDER BY idx.name
            ) AS associated_index

        FROM nse_india_index_constituents c

        JOIN nse_india_index_symbols idx
            ON idx.symbol_id = c.index_id

        GROUP BY c.symbol_id
    ),

    weekly_history AS (

        SELECT
            p.symbol_id,
            s.symbol,
            ai.associated_index as associated_index,

            p.date AS signal_date,
            p.timeframe,

            -- --------------------------------------------------
            -- PRICE DATA
            -- --------------------------------------------------

            p.open AS signal_week_open,
            p.high AS signal_week_high,
            p.low AS signal_week_low,

            COALESCE(p.adj_close, p.close)
                AS signal_week_close,

            p.volume,
            p.delv_pct,
            p.pct_price_change,

            -- --------------------------------------------------
            -- INDICATORS
            -- --------------------------------------------------

            i.ema_3,
            i.ema_5,
            i.ema_7,
            i.ema_9,
            i.ema_10,

            i.sma_20,
            i.sma_50,
            i.sma_100,
            i.sma_200,

            i.sma_10_vol,
            i.sma_20_vol,

            i.rsi_3,
            i.rsi_9,
            i.rsi_14,
            i.rsi_10_ema_21,

            i.ema_rsi_9_3,
            i.ema_rsi_9_5,
            i.wma_rsi_9_21,

            i.rs,
            i.rs_ma,
            i.rs_slope,
            i.rs_ma_rising,
            i.rs_ma_falling

        FROM {price_table} p

        JOIN {indicator_table} i
            ON p.symbol_id = i.symbol_id
            AND p.date = i.date
            AND i.timeframe = '1wk'

        JOIN {symbol_table} s
            ON s.symbol_id = p.symbol_id

        LEFT JOIN associated_indices ai
            ON ai.symbol_id = p.symbol_id

        WHERE p.timeframe = '1wk'
          AND p.date BETWEEN %(start)s AND %(end)s
          AND i.rs > 0

          -- AND i.rs > i.rs_ma
          -- AND i.rs_ma_rising = TRUE
    ),

    weekly_with_lookbacks AS (

        SELECT
            wh.*,

            -- --------------------------------------------------
            -- PREVIOUS WEEK CLOSE
            -- --------------------------------------------------

            LAG(wh.signal_week_close, 1)
                OVER (
                    PARTITION BY wh.symbol_id
                    ORDER BY wh.signal_date
                ) AS close_1w_ago,

            -- --------------------------------------------------
            -- 2-WEEK SMA REFERENCE
            -- --------------------------------------------------

            LAG(wh.sma_20, 2)
                OVER (
                    PARTITION BY wh.symbol_id
                    ORDER BY wh.signal_date
                ) AS sma_20_2w_ago,

            -- --------------------------------------------------
            -- ROLLING 4-WEEK LOW (EXCLUDING CURRENT WEEK)
            -- --------------------------------------------------

            MIN(wh.signal_week_low)
                OVER (
                    PARTITION BY wh.symbol_id
                    ORDER BY wh.signal_date
                    ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING
                ) AS min_low_4w_ago

        FROM weekly_history wh
    )

    SELECT *
    FROM weekly_with_lookbacks

    ORDER BY signal_date, symbol;
    """

    # ----------------------------------------------------------------------
    # EXECUTE QUERY
    # ----------------------------------------------------------------------

    df = pd.read_sql(
        sql,
        engine,
        params={
            "start": start_date,
            "end": end_date
        }
    )

    # ----------------------------------------------------------------------
    # SAFETY GUARD
    # ----------------------------------------------------------------------

    if df is None or df.empty:
        return pd.DataFrame()

    return df
