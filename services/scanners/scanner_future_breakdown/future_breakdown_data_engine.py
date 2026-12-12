
# services/scanners/scanner_future_breakdown/future_breakdown_data_engine.py

import pandas as pd

from config.db_config import ASSET_TABLE_CONFIG
from database.connection import get_engine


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
            s.symbol,
            i.symbol_id,

            -- ------------------------------------------
            -- COMPANY INFORMATION
            -- ------------------------------------------

            si."marketCap" AS marketcap,
            si.sector AS sector,

            -- ------------------------------------------
            -- SIGNAL INFORMATION
            -- ------------------------------------------

            i.timeframe AS signal_timeframe,
            i.date AS signal_date,

            -- ------------------------------------------
            -- PRICE DATA
            -- ------------------------------------------

            p.open AS signal_open,
            p.high AS signal_high,
            p.low AS signal_low,

            COALESCE(p.adj_close, p.close)
                AS signal_close,

            p.volume AS signal_volume,
            p.delv_pct AS signal_delv_pct,
            p.pct_price_change AS signal_pct_price_change,

            -- ------------------------------------------
            -- INDICATORS
            -- ------------------------------------------

            i.ema_3 AS signal_ema_3,
            i.ema_5 AS signal_ema_5,
            i.ema_7 AS signal_ema_7,
            i.ema_9 AS signal_ema_9,
            i.ema_10 AS signal_ema_10,

            i.sma_20 AS signal_sma_20,
            i.sma_50 AS signal_sma_50,
            i.sma_100 AS signal_sma_100,
            i.sma_200 AS signal_sma_200,

            i.sma_10_vol AS signal_sma_10_vol,
            i.sma_20_vol AS signal_sma_20_vol,

            i.rsi_3 AS signal_rsi_3,
            i.rsi_9 AS signal_rsi_9,
            i.rsi_14 AS signal_rsi_14,
            i.rsi_10_ema_21 AS signal_rsi_10_ema_21,

            i.ema_rsi_9_3 AS signal_ema_rsi_9_3,
            i.ema_rsi_9_5 AS signal_ema_rsi_9_5,
            i.wma_rsi_9_21 AS signal_wma_rsi_9_21,

            i.rs AS signal_rs,
            i.rs_ma AS signal_rs_ma,
            i.rs_slope AS signal_rs_slope,
            i.rs_ma_rising AS signal_rs_ma_rising,
            i.rs_ma_falling AS signal_rs_ma_falling,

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
