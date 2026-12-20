# services/scanners/weekly_buy/weekly_buy_data_engine.py

import pandas as pd

from config.db_config import ASSET_TABLE_CONFIG
from database.connection import get_engine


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

    sql = f"""
    WITH weekly_history AS (

        SELECT
            p.symbol_id,
            s.symbol,

            -- -----------------------------------------
            -- SIGNAL INFORMATION
            -- -----------------------------------------

            p.date AS signal_date,
            p.timeframe AS signal_timeframe,
            
            -- -----------------------------------------
            -- COMPANY INFORMATION
            -- -----------------------------------------

            si."marketCap" AS marketcap,
            si.sector AS sector,

            -- -----------------------------------------
            -- PRICE DATA
            -- -----------------------------------------

            p.high AS signal_high,
            p.low AS signal_low,
            p.open AS signal_open,

            COALESCE(p.adj_close, p.close)
                AS signal_close,

            p.volume AS signal_volume,
            p.delv_pct AS signal_delv_pct,
            p.pct_price_change AS signal_pct_price_change,

            -- -----------------------------------------
            -- MOVING AVERAGES
            -- -----------------------------------------

            i.sma_20 AS signal_sma_20,
            i.sma_50 AS signal_sma_50,
            i.sma_200 AS signal_sma_200,

            -- -----------------------------------------
            -- RSI INDICATORS
            -- -----------------------------------------

            i.rsi_3 AS signal_rsi_3,
            i.rsi_9 AS signal_rsi_9,
            i.rsi_10_ema_21 AS signal_rsi_10_ema_21,

            i.ema_rsi_9_3 AS signal_ema_rsi_9_3,
            i.wma_rsi_9_21 AS signal_wma_rsi_9_21,

            -- -----------------------------------------
            -- BOLLINGER BANDS
            -- -----------------------------------------

            i.bb_upper AS signal_bb_upper,
            i.bb_middle AS signal_bb_middle,
            i.bb_lower AS signal_bb_lower,

            -- -----------------------------------------
            -- CHANDELIER EXIT
            -- -----------------------------------------

            i.ce_long_stop AS signal_ce_long_stop,
            i.ce_short_stop AS signal_ce_short_stop,

            i.ce_direction AS signal_ce_direction,

            i.ce_buy_signal AS signal_ce_buy_signal,
            i.ce_sell_signal AS signal_ce_sell_signal,

            -- -----------------------------------------
            -- RELATIVE STRENGTH
            -- -----------------------------------------

            i.rs AS signal_rs,
            i.rs_ma AS signal_rs_ma,
            i.rs_slope AS signal_rs_slope,

            i.rs_ma_rising AS signal_rs_ma_rising,
            i.rs_ma_falling AS signal_rs_ma_falling,

            -- -----------------------------------------
            -- VOLUME INDICATORS
            -- -----------------------------------------

            i.obv AS signal_obv,
            i.obv_sma_21 AS signal_obv_sma_21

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