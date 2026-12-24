"""Shared SQL source for scanner and strategy data engines."""

import pandas as pd

from config.db_config import asset_tables
from database.query import fetch_frame
from services.scanners.common.scanner_data_columns import SCANNER_SIGNAL_COLUMNS_SQL


def signal_source(asset_type: str) -> str:
    """FROM clause joining price (p), indicators (i), symbols (s) and info (si).

    Matches `SCANNER_SIGNAL_COLUMNS_SQL` aliases. Price and indicator rows are
    aligned on symbol, timeframe and date.
    """
    tables = asset_tables(asset_type)
    return f"""
        FROM {tables["price"]} p
        JOIN {tables["indicator"]} i
            ON i.symbol_id = p.symbol_id
           AND i.timeframe = p.timeframe
           AND i.date = p.date
        JOIN {tables["symbol"]} s ON s.symbol_id = p.symbol_id
        LEFT JOIN {tables["info"]} si ON si.symbol_id = s.symbol_id
    """


def read_signals(query: str, start_date: str, end_date: str) -> pd.DataFrame:
    """Run a scanner query that uses %(start)s and %(end)s."""
    return fetch_frame(query, {"start": start_date, "end": end_date})


__all__ = ["SCANNER_SIGNAL_COLUMNS_SQL", "read_signals", "signal_source"]
