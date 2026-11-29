
# services/strategy/scanner_backtest/data_engine.py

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

    # ------------------------------------------------------
    # INDEX ASSOCIATION
    # ------------------------------------------------------

    index_select = ""
    index_join = ""

    if asset_type == "yahoo_india_equity":

        index_select = ", ix.associated_indices"

        index_join = """
            LEFT JOIN LATERAL (
                SELECT
                    STRING_AGG(
                        DISTINCT COALESCE(
                            NULLIF(BTRIM(idx.name), ''),
                            idx.symbol
                        ),
                        ', '
                        ORDER BY COALESCE(
                            NULLIF(BTRIM(idx.name), ''),
                            idx.symbol
                        )
                    ) AS associated_indices

                FROM nse_india_index_constituents c

                JOIN nse_india_index_symbols idx
                    ON idx.symbol_id = c.index_id

                WHERE c.symbol_id = s.symbol_id

            ) ix ON TRUE
        """

    # ------------------------------------------------------
    # DATA QUERY
    # ------------------------------------------------------

    query = f"""

    WITH daily_history AS (

        SELECT
            p.symbol_id,
            p.date,

            p.adj_close AS daily_close,
            i.sma_20 AS daily_sma_20,

            LAG(p.adj_close, 1)
                OVER (
                    PARTITION BY p.symbol_id
                    ORDER BY p.date
                ) AS daily_prev_close,

            LAG(i.sma_20, 1)
                OVER (
                    PARTITION BY p.symbol_id
                    ORDER BY p.date
                ) AS daily_prev_sma_20

        FROM {price_table} p

        JOIN {indicator_table} i
            ON p.symbol_id = i.symbol_id
            AND p.date = i.date
            AND i.timeframe = '1d'

        WHERE p.timeframe = '1d'
          AND p.date BETWEEN
              CAST(%(start)s AS DATE) - INTERVAL '60 days'
              AND CAST(%(end)s AS DATE)
    ),

    weekly_history AS (

        SELECT
            p.symbol_id,
            s.symbol
            {index_select},

            p.date AS signal_date,

            -- Weekly price
            p.high AS signal_week_high,
            p.low AS signal_week_low,
            p.adj_close AS signal_week_close,

            -- Weekly indicators
            i.sma_20,
            i.rsi_3,
            i.rsi_9,
            i.ema_rsi_9_3,
            i.wma_rsi_9_21,
            i.rsi_10_ema_21,
            i.rs,

            -- Latest daily candle within the weekly period
            d.daily_date,
            d.daily_close,
            d.daily_sma_20,
            d.daily_prev_close,
            d.daily_prev_sma_20

        FROM {price_table} p

        JOIN {indicator_table} i
            ON p.symbol_id = i.symbol_id
            AND p.date = i.date
            AND i.timeframe = '1wk'

        JOIN {symbol_table} s
            ON s.symbol_id = p.symbol_id

        LEFT JOIN LATERAL (

            SELECT
                dh.date AS daily_date,
                dh.daily_close,
                dh.daily_sma_20,
                dh.daily_prev_close,
                dh.daily_prev_sma_20

            FROM daily_history dh

            WHERE dh.symbol_id = p.symbol_id
              AND dh.date <= p.date
              AND dh.date > p.date - INTERVAL '7 days'

            ORDER BY dh.date DESC

            LIMIT 1

        ) d ON TRUE

        {index_join}

        WHERE p.timeframe = '1wk'
          AND p.date BETWEEN %(start)s AND %(end)s
    ),

    weekly_with_lookbacks AS (

        SELECT
            wh.*,

            -- Previous weekly close
            LAG(wh.signal_week_close, 1)
                OVER (
                    PARTITION BY wh.symbol_id
                    ORDER BY wh.signal_date
                ) AS close_1w_ago,

            -- Previous SMA reference
            LAG(wh.sma_20, 2)
                OVER (
                    PARTITION BY wh.symbol_id
                    ORDER BY wh.signal_date
                ) AS sma_20_2w_ago,

            -- Rolling four-week low, excluding current week
            MIN(wh.signal_week_low)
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
        query,
        engine,
        params={
            "start": start_date,
            "end": end_date,
        },
    )

    if df is None or df.empty:
        return pd.DataFrame()

    return df
