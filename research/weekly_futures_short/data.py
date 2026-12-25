"""Stored weekly bars and indicators for futures stocks."""

import pandas as pd

from config.db_config import INDIA_EQUITY, asset_tables
from database.query import fetch_frame
from research.weekly_sma20_breakdown.data import START
from services.indicator.indicator_engine import calculate_indicators

PRICES = ["open", "high", "low", "close", "volume"]
INDICATORS = ["sma_20", "sma_50", "sma_200", "rsi_9", "ema_rsi_9_3", "wma_rsi_9_21"]


def load_weekly() -> pd.DataFrame:
    """Every 1wk bar since 1999 with the indicators the rules need, in one query."""
    tables = asset_tables(INDIA_EQUITY)
    frame = fetch_frame(
        f"""
        SELECT p.symbol_id, s.symbol, p.date,
               {", ".join(f"p.{c}" for c in PRICES)}, {", ".join(f"i.{c}" for c in INDICATORS)}
        FROM {tables["price"]} p
        JOIN {tables["symbol"]} s ON s.symbol_id = p.symbol_id
        LEFT JOIN {tables["indicator"]} i
            ON i.symbol_id = p.symbol_id AND i.timeframe = p.timeframe AND i.date = p.date
        WHERE s.is_future = TRUE AND p.timeframe = '1wk' AND p.date >= %(start)s
        ORDER BY p.symbol_id, p.date
        """,
        {"start": START},
    )
    frame["date"] = pd.to_datetime(frame["date"]).astype("datetime64[ns]")
    numbers = PRICES + INDICATORS
    frame[numbers] = frame[numbers].apply(pd.to_numeric, errors="coerce").astype(float)
    return frame


def stale_indicators(bars: pd.DataFrame) -> dict[str, int]:
    """Stored values that differ from the app's own calculation on the same bars."""
    fresh = pd.concat([
        calculate_indicators(rows.assign(adj_close=rows["close"])[["date", *PRICES, "adj_close"]])
        [INDICATORS].set_axis(rows.index)
        for _, rows in bars.groupby("symbol_id")
    ])
    difference = (bars[INDICATORS].fillna(0) - fresh.reindex(bars.index)).abs() > 0.0101
    return {name: int(difference[name].sum()) for name in INDICATORS}
