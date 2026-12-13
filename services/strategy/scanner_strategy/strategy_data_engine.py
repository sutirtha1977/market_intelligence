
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
    # DAILY DATA RETRIEVAL
    # -----------------------------------------------------

    query = f"""
        WITH daily_data AS (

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

                i.sma_20 AS signal_sma_20,
                i.sma_50 AS signal_sma_50,
                i.sma_200 AS signal_sma_200,

                i.rsi_3 AS signal_rsi_3,
                i.rsi_9 AS signal_rsi_9,
                i.rsi_10_ema_21 AS signal_rsi_10_ema_21,

                i.ema_rsi_9_3 AS signal_ema_rsi_9_3,
                i.wma_rsi_9_21 AS signal_wma_rsi_9_21,

                i.rs AS signal_rs,
                i.rs_ma AS signal_rs_ma,
                i.rs_slope AS signal_rs_slope,
                i.rs_ma_rising AS signal_rs_ma_rising,
                i.rs_ma_falling AS signal_rs_ma_falling,

                i.obv AS signal_obv,
                i.obv_sma_21 AS signal_obv_sma_21

            FROM {price_table} p

            JOIN {indicator_table} i
                ON i.symbol_id = p.symbol_id
               AND i.date = p.date
               AND i.timeframe = '1d'

            JOIN {symbol_table} s
                ON s.symbol_id = p.symbol_id

            LEFT JOIN {info_table} si
                ON si.symbol_id = s.symbol_id

            WHERE p.timeframe = '1d'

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

            FROM daily_data d
        )

        -- -------------------------------------------------
        -- BULLISH OBV CONDITION
        -- -------------------------------------------------

        SELECT *

        FROM final_data

        WHERE signal_date BETWEEN
            CAST(%(start)s AS DATE)
            AND CAST(%(end)s AS DATE)

          AND signal_obv IS NOT NULL
          AND signal_obv_sma_21 IS NOT NULL

          AND signal_obv > signal_obv_sma_21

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
