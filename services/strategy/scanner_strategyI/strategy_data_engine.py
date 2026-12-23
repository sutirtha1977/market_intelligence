# services/strategy/scanner_strategyI/strategy_data_engine.py

import pandas as pd

from config.db_config import ASSET_TABLE_CONFIG
from database.connection import get_engine
from services.scanners.common.scanner_data_columns import (
    SCANNER_SIGNAL_COLUMNS_SQL,
)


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

    query = f"""
        WITH daily_data AS (
            SELECT
                {SCANNER_SIGNAL_COLUMNS_SQL}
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
                  CAST(%(start)s AS DATE)
                  AND CAST(%(end)s AS DATE)
        )
        SELECT *
        FROM daily_data
        WHERE signal_ce_direction = 1
          AND signal_low <= signal_ce_long_stop
          AND signal_close > signal_ce_long_stop
          AND signal_low < signal_sma_20
          AND signal_close > signal_sma_20
        ORDER BY signal_date DESC, symbol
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