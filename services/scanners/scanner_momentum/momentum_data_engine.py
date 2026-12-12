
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

    info_table = f"{symbol_table}_info"

    engine = get_engine()

    # ---------------------------------------------------------
    # DYNAMIC PRICE FILTER
    # ---------------------------------------------------------

    price_filter = ""

    if asset_type == "yahoo_india_equity":
        price_filter = """
            AND COALESCE(p.adj_close, p.close) >= 100
        """

    # ---------------------------------------------------------
    # OPTIMIZED WEEKLY SMA 20 CROSSOVER QUERY
    # ---------------------------------------------------------

    query = f"""
    SELECT
        p.symbol_id,
        s.symbol,

        -- ---------------------------------------------
        -- COMPANY INFORMATION
        -- ---------------------------------------------

        si."marketCap" AS marketcap,
        si.sector AS sector,

        -- ---------------------------------------------
        -- SIGNAL INFORMATION
        -- ---------------------------------------------

        p.date AS signal_date,
        p.timeframe AS signal_timeframe,

        -- ---------------------------------------------
        -- PRICE DATA
        -- ---------------------------------------------

        p.open AS signal_open,
        p.high AS signal_high,
        p.low AS signal_low,

        COALESCE(p.adj_close, p.close)
            AS signal_close,

        p.volume AS signal_volume,
        p.delv_pct AS signal_delv_pct,
        p.pct_price_change AS signal_pct_price_change,

        -- ---------------------------------------------
        -- INDICATORS
        -- ---------------------------------------------

        d.ema_3 AS signal_ema_3,
        d.ema_5 AS signal_ema_5,
        d.ema_7 AS signal_ema_7,
        d.ema_9 AS signal_ema_9,
        d.ema_10 AS signal_ema_10,

        d.sma_20 AS signal_sma_20,
        d.sma_50 AS signal_sma_50,
        d.sma_100 AS signal_sma_100,
        d.sma_200 AS signal_sma_200,

        d.sma_10_vol AS signal_sma_10_vol,
        d.sma_20_vol AS signal_sma_20_vol,

        d.rsi_3 AS signal_rsi_3,
        d.rsi_9 AS signal_rsi_9,
        d.rsi_14 AS signal_rsi_14,
        d.rsi_10_ema_21 AS signal_rsi_10_ema_21,

        d.ema_rsi_9_3 AS signal_ema_rsi_9_3,
        d.ema_rsi_9_5 AS signal_ema_rsi_9_5,
        d.wma_rsi_9_21 AS signal_wma_rsi_9_21,

        d.rs AS signal_rs,
        d.rs_ma AS signal_rs_ma,
        d.rs_slope AS signal_rs_slope,
        d.rs_ma_rising AS signal_rs_ma_rising,
        d.rs_ma_falling AS signal_rs_ma_falling,

        -- ---------------------------------------------
        -- PREVIOUS WEEK VALUES
        -- ---------------------------------------------

        prev.previous_close,
        prev.previous_sma_20

    FROM {price_table} p

    JOIN {indicator_table} d
        ON d.symbol_id = p.symbol_id
       AND d.date = p.date
       AND d.timeframe = '1wk'

    JOIN {symbol_table} s
        ON s.symbol_id = p.symbol_id

    LEFT JOIN {info_table} si
        ON si.symbol_id = s.symbol_id

    -- ---------------------------------------------
    -- FETCH IMMEDIATELY PREVIOUS WEEK
    -- ---------------------------------------------

    LEFT JOIN LATERAL (

        SELECT
            COALESCE(pp.adj_close, pp.close)
                AS previous_close,

            pd.sma_20 AS previous_sma_20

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

      {price_filter}

      -- PREVIOUS WEEK VALUES
      AND prev.previous_close IS NOT NULL
      AND prev.previous_sma_20 IS NOT NULL

      -- PREVIOUS WEEK CLOSE <= PREVIOUS WEEK SMA 20
      AND prev.previous_close <= prev.previous_sma_20

      -- CURRENT WEEK CLOSE > CURRENT WEEK SMA 20
      AND COALESCE(p.adj_close, p.close) > d.sma_20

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
