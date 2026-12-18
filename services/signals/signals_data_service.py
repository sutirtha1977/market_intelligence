
from psycopg2 import sql
from config.logger import log


# --------------------------------------------------------------------------
# ASSET TABLE CONFIGURATION
# --------------------------------------------------------------------------

ASSET_TABLE_CONFIG = {
    "yahoo_india_equity": "yahoo_india_equity",
    "yahoo_usa_equity": "yahoo_usa_equity",
    "yahoo_global_index": "yahoo_global_index",
    "yahoo_india_index": "yahoo_india_index",
    "yahoo_commodity": "yahoo_commodity",
    "yahoo_crypto": "yahoo_crypto",
    "yahoo_forex": "yahoo_forex",
    "nse_india_index": "nse_india_index",
}


# --------------------------------------------------------------------------
# FETCH SCANNER SIGNALS WITH LATEST DAILY AND WEEKLY DATA
# --------------------------------------------------------------------------

def fetch_scanner_signals_with_latest_data(cur, asset_type):
    """
    Retrieve scanner signals from the last six months with the latest
    daily and weekly price/indicator data.

    Optimized:
      1. Filter scanner signals first.
      2. Identify distinct symbols from those signals.
      3. Fetch latest daily and weekly rows using indexed lookups.
      4. Join the results back to scanner signals.
    """

    try:
        if asset_type not in ASSET_TABLE_CONFIG:
            raise ValueError(f"Invalid asset_type: {asset_type}")

        prefix = ASSET_TABLE_CONFIG[asset_type]

        price_table = sql.Identifier(f"{prefix}_price")
        indicator_table = sql.Identifier(f"{prefix}_indicators")

        query = sql.SQL("""
            WITH recent_signals AS MATERIALIZED (

                SELECT
                    s.asset_type,
                    s.scanner_name,
                    s.scanner_bias,
                    s.symbol_id,
                    s.symbol,
                    s.signal_date,
                    s.signal_timeframe,
                    s.signal_open,
                    s.signal_high,
                    s.signal_low,
                    s.signal_close,
                    s.signal_pct_price_change

                FROM scanner_signals s

                WHERE
                    s.asset_type = %s
                    AND s.signal_date >= CURRENT_DATE - INTERVAL '6 months'
                    AND s.signal_date <= CURRENT_DATE
            ),

            signal_symbols AS (

                SELECT DISTINCT symbol_id
                FROM recent_signals
            ),

            latest_daily AS MATERIALIZED (

                SELECT
                    ss.symbol_id,
                    latest.*

                FROM signal_symbols ss

                CROSS JOIN LATERAL (

                    SELECT
                        p.date,
                        p.open,
                        p.high,
                        p.low,
                        p.close,

                        i.rsi_3,
                        i.rsi_9,
                        i.ema_rsi_9_3,
                        i.wma_rsi_9_21,

                        i.rs,
                        i.rs_ma,
                        i.rs_slope,
                        i.rs_ma_rising,
                        i.rs_ma_falling,

                        i.ce_long_stop,
                        i.ce_short_stop,
                        i.ce_direction,
                        i.ce_buy_signal,
                        i.ce_sell_signal,

                        i.obv,
                        i.obv_sma_21

                    FROM {price_table} p

                    LEFT JOIN {indicator_table} i
                        ON  i.symbol_id = p.symbol_id
                        AND i.timeframe = p.timeframe
                        AND i.date = p.date

                    WHERE
                        p.symbol_id = ss.symbol_id
                        AND p.timeframe = '1d'

                    ORDER BY p.date DESC
                    LIMIT 1

                ) latest
            ),

            latest_weekly AS MATERIALIZED (

                SELECT
                    ss.symbol_id,
                    latest.*

                FROM signal_symbols ss

                CROSS JOIN LATERAL (

                    SELECT
                        p.date,
                        p.open,
                        p.high,
                        p.low,
                        p.close,

                        i.rsi_3,
                        i.rsi_9,
                        i.ema_rsi_9_3,
                        i.wma_rsi_9_21,

                        i.rs,
                        i.rs_ma,
                        i.rs_slope,
                        i.rs_ma_rising,
                        i.rs_ma_falling,

                        i.ce_long_stop,
                        i.ce_short_stop,
                        i.ce_direction,
                        i.ce_buy_signal,
                        i.ce_sell_signal,

                        i.obv,
                        i.obv_sma_21

                    FROM {price_table} p

                    LEFT JOIN {indicator_table} i
                        ON  i.symbol_id = p.symbol_id
                        AND i.timeframe = p.timeframe
                        AND i.date = p.date

                    WHERE
                        p.symbol_id = ss.symbol_id
                        AND p.timeframe = '1wk'

                    ORDER BY p.date DESC
                    LIMIT 1

                ) latest
            )

            SELECT

                s.asset_type,
                s.scanner_name,
                s.scanner_bias,
                s.symbol_id,
                s.symbol,
                s.signal_date,
                s.signal_timeframe,

                s.signal_open,
                s.signal_high,
                s.signal_low,
                s.signal_close,
                s.signal_pct_price_change,

                -- DAILY DATA

                d.date AS daily_date,

                d.open AS daily_open,
                d.high AS daily_high,
                d.low AS daily_low,
                d.close AS daily_close,

                d.rsi_3 AS daily_rsi_3,
                d.rsi_9 AS daily_rsi_9,
                d.ema_rsi_9_3 AS daily_ema_rsi_9_3,
                d.wma_rsi_9_21 AS daily_wma_rsi_9_21,

                d.rs AS daily_rs,
                d.rs_ma AS daily_rs_ma,
                d.rs_slope AS daily_rs_slope,
                d.rs_ma_rising AS daily_rs_ma_rising,
                d.rs_ma_falling AS daily_rs_ma_falling,

                d.ce_long_stop AS daily_ce_long_stop,
                d.ce_short_stop AS daily_ce_short_stop,
                d.ce_direction AS daily_ce_direction,
                d.ce_buy_signal AS daily_ce_buy_signal,
                d.ce_sell_signal AS daily_ce_sell_signal,

                d.obv AS daily_obv,
                d.obv_sma_21 AS daily_obv_sma_21,

                -- WEEKLY DATA

                w.date AS weekly_date,

                w.open AS weekly_open,
                w.high AS weekly_high,
                w.low AS weekly_low,
                w.close AS weekly_close,

                w.rsi_3 AS weekly_rsi_3,
                w.rsi_9 AS weekly_rsi_9,
                w.ema_rsi_9_3 AS weekly_ema_rsi_9_3,
                w.wma_rsi_9_21 AS weekly_wma_rsi_9_21,

                w.rs AS weekly_rs,
                w.rs_ma AS weekly_rs_ma,
                w.rs_slope AS weekly_rs_slope,
                w.rs_ma_rising AS weekly_rs_ma_rising,
                w.rs_ma_falling AS weekly_rs_ma_falling,

                w.ce_long_stop AS weekly_ce_long_stop,
                w.ce_short_stop AS weekly_ce_short_stop,
                w.ce_direction AS weekly_ce_direction,
                w.ce_buy_signal AS weekly_ce_buy_signal,
                w.ce_sell_signal AS weekly_ce_sell_signal,

                w.obv AS weekly_obv,
                w.obv_sma_21 AS weekly_obv_sma_21

            FROM recent_signals s

            LEFT JOIN latest_daily d
                ON d.symbol_id = s.symbol_id

            LEFT JOIN latest_weekly w
                ON w.symbol_id = s.symbol_id

            ORDER BY
                s.signal_date DESC,
                s.symbol_id;

        """).format(
            price_table=price_table,
            indicator_table=indicator_table,
        )

        cur.execute(query, (asset_type,))

        columns = [desc[0] for desc in cur.description]
        rows = cur.fetchall()

        log(
            f"Retrieved {len(rows)} scanner records "
            f"for {asset_type}"
        )

        return [
            dict(zip(columns, row))
            for row in rows
        ]

    except Exception as e:
        log(f"ERROR retrieving scanner data: {e}")
        raise


# --------------------------------------------------------------------------
# BACKWARD COMPATIBILITY
# --------------------------------------------------------------------------

def get_scanner_data(cur, asset_type):
    return fetch_scanner_signals_with_latest_data(cur, asset_type)
