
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

    engine = get_engine()

    # --------------------------------------------------
    # ASSOCIATED INDEX MAPPING
    # --------------------------------------------------

    index_mapping_cte = ""
    index_mapping_join = ""

    if asset_type == "yahoo_india_equity":

        index_mapping_cte = """
        associated_indices AS (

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
        """

        index_mapping_join = """
        LEFT JOIN associated_indices ai
            ON ai.symbol_id = i.symbol_id
        """

    else:

        index_mapping_cte = """
        associated_indices AS (
            SELECT
                NULL::INTEGER AS symbol_id,
                NULL::TEXT AS associated_index
        ),
        """

        index_mapping_join = """
        LEFT JOIN associated_indices ai
            ON ai.symbol_id = i.symbol_id
        """

    # --------------------------------------------------
    # WEEKLY HISTORY QUERY
    # --------------------------------------------------

    sql = f"""
    WITH
    {index_mapping_cte}

    weekly_history AS (

        SELECT
            s.symbol,
            i.symbol_id,
            ai.associated_index as associated_index,

            i.timeframe,
            i.date AS signal_date,

            -- ------------------------------------------
            -- PRICE DATA
            -- ------------------------------------------

            p.open AS signal_week_open,
            p.high AS signal_week_high,
            p.low AS signal_week_low,

            COALESCE(p.adj_close, p.close)
                AS signal_week_close,

            p.volume,
            p.delv_pct,
            p.pct_price_change,

            -- ------------------------------------------
            -- INDICATORS
            -- ------------------------------------------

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
            i.rs_ma_falling,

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

        {index_mapping_join}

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
