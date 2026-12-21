# services/strategy/scanner_strategyI/strategy_data_engine.py

import pandas as pd

from config.db_config import ASSET_TABLE_CONFIG
from database.connection import get_engine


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
                i.obv_sma_21 AS signal_obv_sma_21,

                -- -----------------------------------------
                -- PREVIOUS WEEKLY CANDLE VALUES
                -- -----------------------------------------

                LAG(i.ce_direction) OVER (
                    PARTITION BY p.symbol_id
                    ORDER BY p.date
                ) AS previous_ce_direction,

                LAG(COALESCE(p.adj_close, p.close)) OVER (
                    PARTITION BY p.symbol_id
                    ORDER BY p.date
                ) AS previous_close,

                LAG(i.sma_20) OVER (
                    PARTITION BY p.symbol_id
                    ORDER BY p.date
                ) AS previous_sma_20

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

              AND s.is_active IS TRUE
              AND s.is_future IS TRUE

              -- -------------------------------------------
              -- DATE RANGE WITH HISTORICAL DATA
              -- -------------------------------------------

              AND p.date BETWEEN
                  CAST(%(start)s AS DATE) - INTERVAL '60 days'
                  AND CAST(%(end)s AS DATE)
        ),

        -- -------------------------------------------------
        -- FINAL DATA
        -- -------------------------------------------------

        final_data AS (

            SELECT
                d.*,

                CASE
                    WHEN d.signal_open IS NOT NULL
                         AND d.signal_open <> 0
                    THEN
                        (
                            (
                                d.signal_close -
                                d.signal_open
                            ) / d.signal_open
                        ) * 100
                    ELSE NULL
                END AS signal_pct_price_change

            FROM weekly_data d
        )

        -- -------------------------------------------------
        -- FINAL SCANNER CONDITIONS
        -- -------------------------------------------------

        SELECT *

        FROM final_data

        WHERE signal_date BETWEEN
            CAST(%(start)s AS DATE)
            AND CAST(%(end)s AS DATE)

          -- -----------------------------------------------
          -- CONDITION 1: WEEKLY CE DIRECTION CHANGED 1 TO -1
          -- -----------------------------------------------

          AND previous_ce_direction = 1
          AND signal_ce_direction = -1

          -- -----------------------------------------------
          -- CONDITION 2: OBV BELOW ITS 21-WEEK SMA
          -- -----------------------------------------------

          -- AND signal_obv IS NOT NULL
          -- AND signal_obv_sma_21 IS NOT NULL

          -- AND signal_obv < signal_obv_sma_21

          -- -----------------------------------------------
          -- CONDITION 3: WEEKLY CLOSE CROSSED BELOW SMA 20
          -- -----------------------------------------------

          AND previous_close IS NOT NULL
          AND previous_sma_20 IS NOT NULL
          AND signal_sma_20 IS NOT NULL

          AND previous_close >= previous_sma_20
          AND signal_close < signal_sma_20

        ORDER BY signal_date DESC, symbol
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