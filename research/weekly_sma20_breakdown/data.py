"""Load weekly bars for futures stocks: as stored, and rebuilt from daily prices."""

from datetime import date

import pandas as pd

from config.db_config import INDIA_EQUITY, asset_tables
from database.query import fetch_frame

START = date(1999, 1, 1)
SMA_PERIOD = 20
PRICES = ["open", "high", "low", "close"]


def load_stored_weekly() -> pd.DataFrame:
    """Stored 1wk bars with their stored SMA 20, in one query."""
    tables = asset_tables(INDIA_EQUITY)
    return _typed(fetch_frame(
        f"""
        SELECT p.symbol_id, s.symbol, p.date, p.open, p.high, p.low, p.close, p.volume, i.sma_20
        FROM {tables["price"]} p
        JOIN {tables["symbol"]} s ON s.symbol_id = p.symbol_id
        LEFT JOIN {tables["indicator"]} i
            ON i.symbol_id = p.symbol_id AND i.timeframe = p.timeframe AND i.date = p.date
        WHERE s.is_future = TRUE AND p.timeframe = '1wk' AND p.date >= %(start)s
        ORDER BY p.symbol_id, p.date
        """,
        {"start": START},
    ))


def load_daily() -> pd.DataFrame:
    """Stored 1d bars, in one query."""
    tables = asset_tables(INDIA_EQUITY)
    return _typed(fetch_frame(
        f"""
        SELECT p.symbol_id, s.symbol, p.date, p.open, p.high, p.low, p.close, p.volume
        FROM {tables["price"]} p
        JOIN {tables["symbol"]} s ON s.symbol_id = p.symbol_id
        WHERE s.is_future = TRUE AND p.timeframe = '1d' AND p.date >= %(start)s
        ORDER BY p.symbol_id, p.date
        """,
        {"start": START},
    ))


def count_futures_symbols() -> int:
    """Stocks flagged is_future, with or without prices."""
    table = asset_tables(INDIA_EQUITY)["symbol"]
    return int(fetch_frame(f"SELECT COUNT(*) AS n FROM {table} WHERE is_future = TRUE")["n"].iloc[0])


def _typed(frame: pd.DataFrame) -> pd.DataFrame:
    frame["date"] = pd.to_datetime(frame["date"]).astype("datetime64[ns]")
    numbers = [c for c in (*PRICES, "volume", "sma_20") if c in frame]
    frame[numbers] = frame[numbers].apply(pd.to_numeric, errors="coerce").astype(float)
    return frame


def add_sma(bars: pd.DataFrame) -> pd.Series:
    """SMA 20 of close per stock, rounded like the stored indicator."""
    return (
        bars.groupby("symbol_id")["close"]
        .transform(lambda close: close.rolling(SMA_PERIOD).mean()).round(2)
    )


def weekly_from_daily(daily: pd.DataFrame) -> pd.DataFrame:
    """Monday-to-Friday bars, dated on their Monday, with SMA 20."""
    daily = daily[(daily[PRICES] > 0).all(axis=1)]
    monday = daily["date"].dt.to_period("W-SUN").dt.start_time.astype("datetime64[ns]")
    bars = (
        daily.assign(date=monday)
        .groupby(["symbol_id", "symbol", "date"], as_index=False, sort=True)
        .agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
             close=("close", "last"), volume=("volume", "sum"))
    )
    bars["sma_20"] = add_sma(bars)
    return bars


def drop_unfinished(bars: pd.DataFrame, today: date) -> pd.DataFrame:
    """Keep bars whose full seven days have passed."""
    return bars[bars["date"] + pd.Timedelta(days=7) <= pd.Timestamp(today)].reset_index(drop=True)


def quality(bars: pd.DataFrame) -> dict[str, float | str]:
    """Facts about one set of weekly bars that affect how far to trust it."""
    gap = bars.groupby("symbol_id")["date"].diff().dt.days
    own = add_sma(bars)
    known = own.notna() & (bars["sma_20"] > 0)
    days = bars["date"].dt.day_name().str[:3].value_counts()
    return {
        "Stocks with prices": bars["symbol_id"].nunique(),
        "Weekly bars": len(bars),
        "First bar": str(bars["date"].min().date()),
        "Last completed bar": str(bars["date"].max().date()),
        "Weeks start on": ", ".join(f"{day} {n:,}" for day, n in days.items()),
        "Bars overlapping the previous one (under 7 days apart)": int((gap < 7).sum()),
        "Stocks with overlapping bars": bars.loc[gap < 7, "symbol_id"].nunique(),
        "Gaps longer than one week": int((gap > 7).sum()),
        "Invalid bars": int((~valid_bars(bars)).sum()),
        "Zero-volume bars": int((bars["volume"].fillna(0) == 0).sum()),
        "Bars without an SMA 20": int((~(bars["sma_20"] > 0)).sum()),
        "SMA 20 values that differ from a recalculation": int(
            ((bars["sma_20"] - own).abs()[known] > 0.0101).sum()),
    }


def valid_bars(bars: pd.DataFrame) -> pd.Series:
    """Positive prices with open and close inside the high-low range (1 paisa tolerance)."""
    body = bars[["open", "close"]]
    return (
        (bars[PRICES] > 0).all(axis=1)
        & (body.max(axis=1) <= bars["high"] + 0.0101) & (body.min(axis=1) >= bars["low"] - 0.0101)
    )
