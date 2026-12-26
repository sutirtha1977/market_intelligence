"""Weekly Long signals. All the scan rules are applied here, in SQL.

Only matching weeks are returned: the look-backs and rules run on a few narrow
columns, and the full scanner columns are read for the matches alone.
"""

import pandas as pd

from config.db_config import INDIA_EQUITY, asset_tables
from services.scanners.common.scanner_query import (
    SCANNER_SIGNAL_COLUMNS_SQL,
    read_signals,
    signal_source,
)

# History read before the scan start, so the first weeks of a year have a full
# four-week look-back.
WARMUP_DAYS = 70


def weekly_long_data_engine(
    asset_type: str, start_date: str, end_date: str
) -> pd.DataFrame:
    """Weekly signals dated between `start_date` and `end_date`."""
    tables = asset_tables(asset_type)
    price_rule = "AND close >= 100" if asset_type == INDIA_EQUITY else ""
    return read_signals(
        f"""
        WITH bars AS (
            SELECT p.symbol_id, p.date, p.close, p.low, p.pct_price_change,
                   i.sma_20, i.sma_50, i.sma_100, i.sma_200,
                   i.rsi_3, i.rsi_9, i.ema_rsi_9_3, i.wma_rsi_9_21,
                   i.obv, i.obv_sma_13
            FROM {tables["price"]} p
            JOIN {tables["indicator"]} i
                ON i.symbol_id = p.symbol_id
               AND i.timeframe = p.timeframe
               AND i.date = p.date
            WHERE p.timeframe = '1wk'
              AND p.date BETWEEN %(start)s::date - {WARMUP_DAYS} AND %(end)s
        ),
        with_lookbacks AS (
            SELECT bars.*,
                   LAG(close, 1) OVER history AS close_1w_ago,
                   LAG(sma_20, 2) OVER history AS sma_20_2w_ago,
                   -- Lowest low of the previous 4 weeks, excluding this week.
                   MIN(low) OVER (
                       history ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING
                   ) AS min_low_4w_ago
            FROM bars
            WINDOW history AS (PARTITION BY symbol_id ORDER BY date)
        ),
        matches AS MATERIALIZED (
            SELECT symbol_id, date, close_1w_ago, sma_20_2w_ago, min_low_4w_ago
            FROM with_lookbacks
            WHERE date >= %(start)s
              -- Trend: close against the moving averages.
              AND close >= sma_20
              AND close > sma_50
              AND close > sma_100
              AND close > sma_200
              {price_rule}
              -- Weekly low <= the lowest low of the previous 4 weeks.
              AND low <= min_low_4w_ago
              -- SMA 20 above its value 2 weeks ago.
              AND sma_20 > sma_20_2w_ago
              -- Weekly close >= previous week's close.
              AND close >= close_1w_ago
              -- RSI(3) > RSI(9) > EMA(RSI 9, 3) > WMA(RSI 9, 21), and RSI(3) > 50.
              AND rsi_3 > rsi_9
              AND rsi_9 > ema_rsi_9_3
              AND ema_rsi_9_3 > wma_rsi_9_21
              AND rsi_3 > 50
              -- OBV above its 13-week average.
              AND obv > obv_sma_13
              -- Weekly price change below 10%%.
              AND pct_price_change < 10
        )
        SELECT {SCANNER_SIGNAL_COLUMNS_SQL},
               m.close_1w_ago, m.sma_20_2w_ago, m.min_low_4w_ago
        {signal_source(asset_type)}
        JOIN matches m ON m.symbol_id = p.symbol_id AND m.date = p.date
        WHERE p.timeframe = '1wk'
        ORDER BY signal_date, symbol
        """,
        start_date,
        end_date,
    )
