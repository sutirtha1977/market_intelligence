"""Weekly Long candidates with their look-back values."""

import pandas as pd

from config.db_config import INDIA_EQUITY
from services.scanners.common.scanner_query import (
    SCANNER_SIGNAL_COLUMNS_SQL,
    read_signals,
    signal_source,
)


def weekly_long_data_engine(
    asset_type: str, start_date: str, end_date: str
) -> pd.DataFrame:
    """Weekly bars closing above SMA 20/50/100/200, with prior-week context."""
    price_filter = "AND signal_close >= 100" if asset_type == INDIA_EQUITY else ""
    return read_signals(
        f"""
        WITH weekly_history AS (
            SELECT {SCANNER_SIGNAL_COLUMNS_SQL}
            {signal_source(asset_type)}
            WHERE p.timeframe = '1wk'
              AND p.date BETWEEN %(start)s AND %(end)s
        ),
        with_lookbacks AS (
            SELECT wh.*,
                   LAG(signal_close, 1) OVER history AS close_1w_ago,
                   LAG(signal_sma_20, 2) OVER history AS sma_20_2w_ago,
                   -- Lowest low of the previous 4 weeks, excluding this week.
                   MIN(signal_low) OVER (
                       history ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING
                   ) AS min_low_4w_ago
            FROM weekly_history wh
            WINDOW history AS (PARTITION BY symbol_id ORDER BY signal_date)
        )
        SELECT *
        FROM with_lookbacks
        WHERE signal_close >= signal_sma_20
          AND signal_close > signal_sma_50
          AND signal_close > signal_sma_100
          AND signal_close > signal_sma_200
          {price_filter}
        ORDER BY signal_date, symbol
        """,
        start_date,
        end_date,
    )
