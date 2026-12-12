# services/strategy/scanner_strategy/strategy_data_engine.py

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

    index_select = ""
    index_join = ""

    if asset_type == "yahoo_india_equity":

        index_select = ", idx.associated_indices"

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
    # DAILY DATA RETRIEVAL
    # -----------------------------------------------------

    query = f"""
        WITH daily_data AS (

            SELECT
                p.symbol_id,
                s.symbol
                {index_select},

                p.date AS signal_date,

                p.high AS daily_high,
                p.low AS daily_low,
                p.adj_close AS daily_close,
                p.volume AS daily_volume,

                i.sma_20 AS daily_sma_20,

                i.rsi_3,
                i.rsi_9,
                i.ema_rsi_9_3,
                i.wma_rsi_9_21,
                i.rsi_10_ema_21,
                i.rs

            FROM {price_table} p

            JOIN {indicator_table} i
                ON i.symbol_id = p.symbol_id
                AND i.date = p.date
                AND i.timeframe = '1d'

            JOIN {symbol_table} s
                ON s.symbol_id = p.symbol_id

            {index_join}

            WHERE p.timeframe = '1d'
              AND p.date BETWEEN
                  CAST(%(start)s AS DATE) - INTERVAL '30 days'
                  AND CAST(%(end)s AS DATE)
        ),

        daily_with_previous AS (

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

            FROM daily_data d
        )

        SELECT *
        FROM daily_with_previous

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

    return df
