"""Momentum Long signals. All the scan rules are applied here, in SQL.

The rules on the current week are filtered first, so the previous-week lookup
runs only for rows that pass them and only signals are returned.
"""

import pandas as pd

from config.db_config import INDIA_EQUITY, asset_tables
from services.scanners.common.scanner_query import (
    SCANNER_SIGNAL_COLUMNS_SQL,
    read_signals,
    signal_source,
)


def data_engine(asset_type: str, start_date: str, end_date: str) -> pd.DataFrame:
    """Weekly signals dated between `start_date` and `end_date`."""
    tables = asset_tables(asset_type)
    price_filter = "AND p.close >= 100" if asset_type == INDIA_EQUITY else ""
    return read_signals(
        f"""
        SELECT {SCANNER_SIGNAL_COLUMNS_SQL},
               prev.previous_close, prev.previous_sma_20,
               prev.previous_rsi_3, prev.previous_rsi_9,
               prev.previous_ema_rsi_9_3, prev.previous_wma_rsi_9_21
        {signal_source(asset_type)}
        -- The previous bar may fall before the start date, so it is looked up
        -- directly instead of with a window over the filtered range.
        LEFT JOIN LATERAL (
            SELECT pp.close AS previous_close,
                   pi.sma_20 AS previous_sma_20,
                   pi.rsi_3 AS previous_rsi_3,
                   pi.rsi_9 AS previous_rsi_9,
                   pi.ema_rsi_9_3 AS previous_ema_rsi_9_3,
                   pi.wma_rsi_9_21 AS previous_wma_rsi_9_21
            FROM {tables["price"]} pp
            JOIN {tables["indicator"]} pi
                ON pi.symbol_id = pp.symbol_id
               AND pi.timeframe = pp.timeframe
               AND pi.date = pp.date
            WHERE pp.symbol_id = p.symbol_id
              AND pp.timeframe = '1wk'
              AND pp.date < p.date
            ORDER BY pp.date DESC
            LIMIT 1
        ) prev ON TRUE
        WHERE p.timeframe = '1wk'
          AND p.date BETWEEN %(start)s AND %(end)s
          {price_filter}
          -- Trend: close against the moving averages.
          AND p.close >= i.sma_20
          AND p.close > i.sma_50
          AND p.close > i.sma_100
          AND p.close > i.sma_200
          -- This week RSI(9) > WMA(RSI 9, 21); last week it was below.
          AND i.rsi_9 > i.wma_rsi_9_21
          AND prev.previous_rsi_9 < prev.previous_wma_rsi_9_21
          -- WMA(RSI 9, 21) between 30 and 50.
          AND i.wma_rsi_9_21 BETWEEN 30 AND 50
          -- OBV above its 13-week average.
          AND i.obv > i.obv_sma_13
          -- Weekly price change below 10%%.
          AND p.pct_price_change < 10
          AND prev.previous_close IS NOT NULL
          AND prev.previous_sma_20 IS NOT NULL
          -- Rules switched off. Remove the leading "--" to use one.
          -- AND prev.previous_rsi_3 < prev.previous_rsi_9
          -- AND i.rsi_3 > i.rsi_9
          -- AND prev.previous_ema_rsi_9_3 < prev.previous_wma_rsi_9_21
          -- AND i.ema_rsi_9_3 > i.wma_rsi_9_21
          -- AND i.sma_20 > prev.previous_sma_20
        ORDER BY p.date DESC, s.symbol
        """,
        start_date,
        end_date,
    )
