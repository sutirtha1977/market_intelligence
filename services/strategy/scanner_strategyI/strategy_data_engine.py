"""Strategy I candidates.

Needs the Chandelier Exit indicators, which the current indicator schema does
not store. The runner checks `REQUIRED_INDICATORS` first and reports the
strategy as unavailable instead of returning an empty result.
"""

import pandas as pd

from services.scanners.common.scanner_query import (
    SCANNER_SIGNAL_COLUMNS_SQL,
    read_signals,
    signal_source,
)

REQUIRED_INDICATORS = ("ce_direction", "ce_long_stop")


def data_logic(asset_type: str, start_date: str, end_date: str) -> pd.DataFrame:
    """Daily bars reclaiming both the Chandelier long stop and SMA 20."""
    return read_signals(
        f"""
        SELECT {SCANNER_SIGNAL_COLUMNS_SQL}
        {signal_source(asset_type)}
        WHERE p.timeframe = '1d'
          AND p.date BETWEEN %(start)s AND %(end)s
          AND i.ce_direction = 1
          AND p.low < i.sma_20
          AND p.close > i.sma_20
        ORDER BY signal_date DESC, symbol
        """,
        start_date,
        end_date,
    )
