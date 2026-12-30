"""Stored price and indicator history for one symbol.

Every chart in the app reads through `fetch_price_history`, so prices,
indicators and date handling are identical on every page.
"""

from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd

from config.constants import FREQUENCIES
from config.db_config import asset_tables
from database.equity.indicators import INDICATOR_COLUMNS
from database.query import fetch_frame

PRICE_COLUMNS = ("open", "high", "low", "close", "volume", "deliv_per")


def fetch_price_history(
    asset_key: str,
    symbol_id: int,
    timeframe: str = "1d",
    *,
    bars: int | None = None,
    start: date | None = None,
    end: date | None = None,
    indicators: tuple[str, ...] = (),
) -> pd.DataFrame:
    """Return ascending OHLCV and delivery % rows joined with the requested indicators.

    Args:
        bars: Keep only the most recent N bars.
        start, end: Optional inclusive date bounds.
        indicators: Indicator columns to include; only these are read.

    OHLC values are the raw traded prices, which is also what the stored
    indicators are computed from.
    """
    tables = asset_tables(asset_key)
    if timeframe not in FREQUENCIES:
        raise ValueError(f"Unknown timeframe: {timeframe!r}")
    unknown = set(indicators) - set(INDICATOR_COLUMNS)
    if unknown:
        raise ValueError(f"Unknown indicator columns: {sorted(unknown)}")

    selected = ", ".join(
        ["p.date", *(f"p.{c}" for c in PRICE_COLUMNS), *(f"i.{c}" for c in indicators)]
    )
    join = (
        f"""LEFT JOIN {tables["indicator"]} i
            ON i.symbol_id = p.symbol_id
           AND i.timeframe = p.timeframe
           AND i.date = p.date"""
        if indicators
        else ""
    )
    params: dict[str, Any] = {"symbol_id": int(symbol_id), "timeframe": timeframe}
    bounds = ""
    if start is not None:
        bounds += " AND p.date >= %(start)s"
        params["start"] = start
    if end is not None:
        bounds += " AND p.date <= %(end)s"
        params["end"] = end
    limit = ""
    if bars is not None:
        limit = "LIMIT %(bars)s"
        params["bars"] = int(bars)

    frame = fetch_frame(
        f"""
        SELECT {selected}
        FROM {tables["price"]} p
        {join}
        WHERE p.symbol_id = %(symbol_id)s
          AND p.timeframe = %(timeframe)s{bounds}
        ORDER BY p.date DESC
        {limit}
        """,
        params,
    )
    frame["date"] = pd.to_datetime(frame["date"])
    return frame.iloc[::-1].reset_index(drop=True)


def fetch_price_history_around(
    asset_key: str,
    symbol_id: int,
    timeframe: str,
    around: str | date | datetime,
    *,
    days: int = 300,
    indicators: tuple[str, ...] = (),
) -> pd.DataFrame:
    """Return history within `days` calendar days either side of a date."""
    center = pd.Timestamp(around)
    if pd.isna(center):
        raise ValueError("A valid date is required")
    window = timedelta(days=days)
    return fetch_price_history(
        asset_key,
        symbol_id,
        timeframe,
        start=center.date() - window,
        end=center.date() + window,
        indicators=indicators,
    )


def fetch_recent_closes(
    asset_key: str, symbol_ids: tuple[int, ...], bars: int
) -> dict[int, list[float]]:
    """The last `bars` daily closes of several symbols, oldest first, in one query."""
    tables = asset_tables(asset_key)
    frame = fetch_frame(
        f"""
        SELECT wanted.symbol_id, recent.close
        FROM unnest(%(ids)s::int[]) AS wanted(symbol_id)
        CROSS JOIN LATERAL (
            SELECT date, close FROM {tables["price"]}
            WHERE symbol_id = wanted.symbol_id AND timeframe = '1d' AND close IS NOT NULL
            ORDER BY date DESC
            LIMIT %(bars)s
        ) recent
        ORDER BY wanted.symbol_id, recent.date
        """,
        {"ids": [int(i) for i in symbol_ids], "bars": int(bars)},
    )
    return {
        int(symbol_id): [float(v) for v in rows["close"]]
        for symbol_id, rows in frame.groupby("symbol_id")
    }
