
# services/scanners/scanner_momentum/momentum_data_engine.py

import pandas as pd

from config.db_config import ASSET_TABLE_CONFIG
from database.connection import get_engine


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

    engine = get_engine()

    # ---------------------------------------------------------
    # DYNAMIC PRICE FILTER
    # ---------------------------------------------------------

    price_filter = ""

    if asset_type == "yahoo_india_equity":
        price_filter = "AND COALESCE(p.adj_close, p.close) >= 100"

    # ---------------------------------------------------------
    # DYNAMIC INDEX MAPPING
    # ---------------------------------------------------------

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
            ON ai.symbol_id = p.symbol_id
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
            ON ai.symbol_id = p.symbol_id
        """

    # ---------------------------------------------------------
    # DAILY SMA 20 CROSSOVER QUERY
    # ---------------------------------------------------------

    query = f"""
    WITH
    {index_mapping_cte}

    base AS (

        SELECT
            p.symbol_id,
            s.symbol,
            ai.associated_index as associated_index,

            p.date AS signal_date,
            p.timeframe,

            -- ---------------------------------------------
            -- PRICE DATA
            -- ---------------------------------------------

            p.open AS signal_week_open,
            p.high AS signal_week_high,
            p.low  AS signal_week_low,

            COALESCE(p.adj_close, p.close)
                AS signal_week_close,

            p.volume,
            p.delv_pct,
            p.pct_price_change,

            -- ---------------------------------------------
            -- INDICATORS
            -- ---------------------------------------------

            d.ema_3,
            d.ema_5,
            d.ema_7,
            d.ema_9,
            d.ema_10,

            d.sma_20,
            d.sma_50,
            d.sma_100,
            d.sma_200,

            d.sma_10_vol,
            d.sma_20_vol,

            d.rsi_3,
            d.rsi_9,
            d.rsi_14,
            d.rsi_10_ema_21,

            d.ema_rsi_9_3,
            d.ema_rsi_9_5,
            d.wma_rsi_9_21,

            d.rs,
            d.rs_ma,
            d.rs_slope,
            d.rs_ma_rising,
            d.rs_ma_falling,

            -- ---------------------------------------------
            -- PREVIOUS DAY VALUES
            -- ---------------------------------------------

            LAG(COALESCE(p.adj_close, p.close)) OVER (
                PARTITION BY p.symbol_id
                ORDER BY p.date
            ) AS previous_close,

            LAG(d.sma_20) OVER (
                PARTITION BY p.symbol_id
                ORDER BY p.date
            ) AS previous_sma_20

        FROM {price_table} p

        JOIN {indicator_table} d
            ON d.symbol_id = p.symbol_id
           AND d.date = p.date
           AND d.timeframe = '1wk'

        JOIN {symbol_table} s
            ON s.symbol_id = p.symbol_id

        {index_mapping_join}

        WHERE p.timeframe = '1wk'
          AND p.date BETWEEN %(start)s AND %(end)s
          {price_filter}
    )

    SELECT *

    FROM base

    WHERE
        previous_close IS NOT NULL
        AND previous_sma_20 IS NOT NULL

        -- PREVIOUS CLOSE BELOW OR EQUAL TO SMA 20
        AND previous_close <= previous_sma_20

        -- CURRENT CLOSE ABOVE SMA 20
        AND signal_week_close > sma_20

    ORDER BY signal_date DESC;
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
