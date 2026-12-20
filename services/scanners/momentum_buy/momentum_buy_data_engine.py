
# services/scanners/momentum_buy/momentum_buy_data_engine.py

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
        -- SIGNAL INFORMATION
        -- ---------------------------------------------

        p.date AS signal_date,
        p.timeframe AS signal_timeframe,

        -- ---------------------------------------------
        -- COMPANY INFORMATION
        -- ---------------------------------------------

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
        i.obv_sma_21 AS signal_obv_sma_21,

        -- ---------------------------------------------
        -- PREVIOUS WEEK VALUES
        -- ---------------------------------------------

        prev.previous_close,
        prev.previous_sma_20

    FROM {price_table} p

    JOIN {indicator_table} i
        ON i.symbol_id = p.symbol_id
       AND i.date = p.date
       AND i.timeframe = '1wk'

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
      AND COALESCE(p.adj_close, p.close) > i.sma_20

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
