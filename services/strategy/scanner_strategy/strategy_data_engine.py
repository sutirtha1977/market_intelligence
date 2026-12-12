
import pandas as pd

from config.db_config import ASSET_TABLE_CONFIG
from database.connection import get_engine


def data_logic(
    asset_type: str,
    start_date: str,
    end_date: str,
) -> pd.DataFrame:

    tables = ASSET_TABLE_CONFIG[asset_type]

    symbol_table = tables["symbol"]
    price_table = tables["price"]
    indicator_table = tables["indicator"]

    engine = get_engine()

    # -----------------------------------------------------
    # OPTIONAL: INDIAN EQUITY INDEX ASSOCIATION
    # -----------------------------------------------------

    index_select = """
        NULL::TEXT AS associated_indices
    """

    index_join = ""

    if asset_type == "yahoo_india_equity":

        index_select = """
            idx.associated_indices AS associated_indices
        """

        index_join = """
            LEFT JOIN (
                SELECT
                    c.symbol_id,
                    STRING_AGG(
                        DISTINCT COALESCE(
                            NULLIF(BTRIM(ins.name), ''),
                            ins.symbol
                        ),
                        ', '
                    ) AS associated_indices

                FROM nse_india_index_constituents c

                JOIN nse_india_index_symbols ins
                    ON ins.symbol_id = c.index_id

                GROUP BY c.symbol_id
            ) idx
                ON idx.symbol_id = s.symbol_id
        """

    # -----------------------------------------------------
    # WEEKLY DATA RETRIEVAL
    # -----------------------------------------------------

    query = f"""
        WITH weekly_data AS (

            SELECT
                p.symbol_id,
                s.symbol,

                {index_select},

                p.date AS signal_date,
                p.timeframe,
                
                p.high AS signal_week_high,
                p.low AS signal_week_low,
                p.open AS signal_week_open,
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
                ON i.symbol_id = p.symbol_id
                AND i.date = p.date
                AND i.timeframe = '1wk'

            JOIN {symbol_table} s
                ON s.symbol_id = p.symbol_id

            {index_join}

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

                MIN(d.daily_low)
                    OVER (
                        PARTITION BY d.symbol_id
                        ORDER BY d.signal_date
                        ROWS BETWEEN 4 PRECEDING
                        AND CURRENT ROW
                    ) AS daily_min_low_5,

                MIN(d.daily_low)
                    OVER (
                        PARTITION BY d.symbol_id
                        ORDER BY d.signal_date
                        ROWS BETWEEN 9 PRECEDING
                        AND CURRENT ROW
                    ) AS daily_min_low_10

            FROM weekly_data d
        ),

        -- -------------------------------------------------
        -- PREVIOUS WEEK VALUES
        -- -------------------------------------------------

        weekly_with_previous AS (

            SELECT
                d.*,

                LAG(d.daily_close)
                    OVER (
                        PARTITION BY d.symbol_id
                        ORDER BY d.signal_date
                    ) AS daily_prev_close,

                LAG(d.daily_sma_20)
                    OVER (
                        PARTITION BY d.symbol_id
                        ORDER BY d.signal_date
                    ) AS daily_prev_sma_20

            FROM weekly_with_rolling d
        ),

        -- -------------------------------------------------
        -- FINAL DATA
        -- -------------------------------------------------

        final_data AS (

            SELECT
                d.*,

                d.daily_high AS signal_week_high,
                d.daily_low AS signal_week_low,
                d.daily_close AS signal_week_close,
                d.daily_open AS signal_week_open,

                CASE
                    WHEN d.daily_open IS NOT NULL
                         AND d.daily_open <> 0
                    THEN
                        (
                            (
                                d.daily_close -
                                d.daily_open
                            ) / d.daily_open
                        ) * 100
                    ELSE NULL
                END AS pct_price_change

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

    df = pd.read_sql(
        query,
        engine,
        params={
            "start": start_date,
            "end": end_date,
        },
    )

    if df.empty:
        return pd.DataFrame()
    print("DATA ENGINE:", df.columns.tolist())
    print("INDEX COLUMN:", "associated_indices" in df.columns)
    return df


# -----------------------------------------------------
