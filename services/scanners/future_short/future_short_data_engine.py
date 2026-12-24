"""Weekly history for symbols with listed futures."""

import pandas as pd

from services.scanners.common.scanner_query import (
    SCANNER_SIGNAL_COLUMNS_SQL,
    read_signals,
    signal_source,
)


def future_short_data_engine(
    asset_type: str, start_date: str, end_date: str
) -> pd.DataFrame:
    """Weekly bars for futures symbols with the previous week's RSI values."""
    return read_signals(
        f"""
        SELECT {SCANNER_SIGNAL_COLUMNS_SQL},
               LAG(i.rsi_9) OVER history AS prev_rsi_9,
               LAG(i.wma_rsi_9_21) OVER history AS prev_wma_rsi_9_21,
               LAG(i.ema_rsi_9_3) OVER history AS prev_ema_rsi_9_3
        {signal_source(asset_type)}
        WHERE s.is_future = TRUE
          AND p.timeframe = '1wk'
          AND p.date BETWEEN %(start)s AND %(end)s
        WINDOW history AS (PARTITION BY p.symbol_id ORDER BY p.date)
        ORDER BY signal_date, symbol
        """,
        start_date,
        end_date,
    )
