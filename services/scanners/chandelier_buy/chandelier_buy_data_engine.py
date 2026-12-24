"""Chandelier Buy candidates.

Needs `ce_buy_signal`, which the current indicator schema does not store. The
runner checks `REQUIRED_INDICATORS` first and reports the scan as unavailable.
"""

import pandas as pd

from services.scanners.common.scanner_query import (
    SCANNER_SIGNAL_COLUMNS_SQL,
    read_signals,
    signal_source,
)

REQUIRED_INDICATORS = ("ce_buy_signal",)


def data_logic(asset_type: str, start_date: str, end_date: str) -> pd.DataFrame:
    """Weekly closes above the upper Bollinger band with a Chandelier buy."""
    return read_signals(
        f"""
        SELECT {SCANNER_SIGNAL_COLUMNS_SQL}, i.ce_buy_signal AS signal_ce_buy_signal
        {signal_source(asset_type)}
        WHERE p.timeframe = '1wk'
          AND p.date BETWEEN %(start)s AND %(end)s
          AND p.close > i.bb_upper
          AND i.ce_buy_signal IS TRUE
        ORDER BY signal_date, symbol
        """,
        start_date,
        end_date,
    )
