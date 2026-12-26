"""Strategy I candidates with their previous-day values."""

import pandas as pd

from config.db_config import asset_tables
from services.scanners.common.scanner_query import (
    SCANNER_SIGNAL_COLUMNS_SQL,
    read_signals,
    signal_source,
)

REQUIRED_INDICATORS = ("bb_upper",)


def data_logic(asset_type: str, start_date: str, end_date: str) -> pd.DataFrame:
    """Daily bars above ₹100, the upper band and SMA 20/50/100/200, with previous-day context.

    "Previous day" is the symbol's own previous bar that traded, so zero-volume
    rows are skipped. It can be up to 30 days before the start, so the first days
    of a year have one too.

    The price rules run first and the previous bar is then looked up by primary
    key for those rows only, which avoids sorting every bar of the year.
    """
    price_table = asset_tables(asset_type)["price"]
    return read_signals(
        f"""
        WITH candidates AS (
            SELECT {SCANNER_SIGNAL_COLUMNS_SQL}
            {signal_source(asset_type)}
            WHERE p.timeframe = '1d'
              AND p.volume > 0
              AND p.date BETWEEN %(start)s AND %(end)s
              AND p.deliv_per > 0  -- none before October 2019
              AND p.close > 100
              AND p.pct_price_change < 5
              AND i.bb_upper > 0  -- 0 marks the warm-up bars
              AND p.close >= i.bb_upper
              AND p.close > i.sma_20
            --   AND p.close > i.sma_50
            --  AND p.close > i.sma_100
            --  AND p.close > i.sma_200
            --  AND i.sma_200 > 0  -- 0 marks under 200 bars of history
        )
        SELECT c.*, previous.*
        FROM candidates c
        CROSS JOIN LATERAL (
            SELECT q.close AS close_1d_ago,
                   q.volume AS volume_1d_ago,
                   q.deliv_per AS deliv_per_1d_ago,
                   q.deliv_qty AS deliv_qty_1d_ago
            FROM {price_table} q
            WHERE q.symbol_id = c.symbol_id
              AND q.timeframe = '1d'
              AND q.volume > 0
              AND q.date < c.signal_date
              AND q.date >= %(start)s::date - 30
            ORDER BY q.date DESC
            LIMIT 1
        ) previous
        ORDER BY c.signal_date DESC, c.symbol
        """,
        start_date,
        end_date,
    )
