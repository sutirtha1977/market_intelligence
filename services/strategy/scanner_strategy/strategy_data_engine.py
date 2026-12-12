
# services/scanners/your_scanner/data_logic.py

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
                -- COMPANY INFORMATION
                -- -----------------------------------------

                si."marketCap" AS marketcap,
                si.sector AS sector,

                -- -----------------------------------------
                -- SIGNAL INFORMATION
                -- -----------------------------------------

                p.date AS signal_date,
                p.timeframe AS signal_timeframe,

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
                -- INDICATORS
                -- -----------------------------------------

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
                i.rs_ma_falling AS signal_rs_ma_falling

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
                  CAST(%(start)s AS DATE) - INTERVAL '30 weeks'
                  AND CAST(%(end)s AS DATE)
        ),

        -- -------------------------------------------------
        -- ROLLING 5-WEEK AND 10-WEEK LOW
        -- -------------------------------------------------

        weekly_with_rolling AS (

            SELECT
                d.*,

                MIN(d.signal_low)
                    OVER (
                        PARTITION BY d.symbol_id
                        ORDER BY d.signal_date
                        ROWS BETWEEN 4 PRECEDING
                        AND CURRENT ROW
                    ) AS signal_min_low_5w,

                MIN(d.signal_low)
                    OVER (
                        PARTITION BY d.symbol_id
                        ORDER BY d.signal_date
                        ROWS BETWEEN 9 PRECEDING
                        AND CURRENT ROW
                    ) AS signal_min_low_10w

            FROM weekly_data d
        ),

        -- -------------------------------------------------
        -- PREVIOUS WEEK VALUES
        -- -------------------------------------------------

        weekly_with_previous AS (

            SELECT
                d.*,

                LAG(d.signal_close)
                    OVER (
                        PARTITION BY d.symbol_id
                        ORDER BY d.signal_date
                    ) AS previous_close,

                LAG(d.signal_sma_20)
                    OVER (
                        PARTITION BY d.symbol_id
                        ORDER BY d.signal_date
                    ) AS previous_sma_20

            FROM weekly_with_rolling d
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

            FROM weekly_with_previous d
        )

        -- -------------------------------------------------
        -- FINAL OUTPUT
        -- -------------------------------------------------

        SELECT *

        FROM final_data

        WHERE signal_date BETWEEN
            CAST(%(start)s AS DATE)
            AND CAST(%(end)s AS DATE)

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
