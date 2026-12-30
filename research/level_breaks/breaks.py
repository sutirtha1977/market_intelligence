"""Find level breaks using only information known before each session's open.

Forward-looking outcomes live in outcomes.py; nothing here reads a later bar.
"""

from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
SOURCE = HERE.parent / "sma_trend_support" / "results"
RESULTS = HERE / "results"
START, END = pd.Timestamp("2005-01-01"), pd.Timestamp("2026-12-28")
BAD_DATES = pd.to_datetime(["2005-07-28", "2009-05-18", "2025-03-18"])
GAP, BODY, HEAVY = 0.5, 1.0, 2.0
LEVELS = ("sma20", "zone", "high55")


def add_features(d: pd.DataFrame) -> pd.DataFrame:
    """Add prior-only ATR, volume ratio and candle measures."""
    d = d.sort_values(["symbol", "date"]).reset_index(drop=True)
    g = d.groupby("symbol", sort=False)
    prev = g["close"].shift()
    d["prev"], d["bar"] = prev, g.cumcount()
    tr = (np.maximum(d["high"], prev) - np.minimum(d["low"], prev)) / prev
    by = d["symbol"]
    d["atr"] = tr.groupby(by).transform(lambda s: s.shift().rolling(20).mean())
    d["vol_ratio"] = d["volume"] / g["volume"].transform(lambda s: s.shift().rolling(20).mean())
    value = d["close"] * d["volume"]
    d["turnover"] = value.groupby(by).transform(lambda s: s.shift().rolling(20).mean())
    unit = d["atr"] * prev
    d["move"] = (d["close"] - prev) / unit
    d["gap"] = (d["open"] - prev) / unit
    d["body"] = (d["close"] - d["open"]) / unit
    d["sma"] = g["close"].transform(lambda s: s.rolling(20).mean())
    d["sma_level"] = g["close"].transform(lambda s: s.shift().rolling(19).mean())
    return d


def side_run(close: pd.Series, line: pd.Series, by: pd.Series, sign: int) -> pd.Series:
    """True where the 10 closes before today were all on the far side of the line."""
    far = ((line - close) * sign > 0).astype(float)
    return far.groupby(by).transform(lambda s: s.shift().rolling(10).sum()) == 10


def zone_levels(high, low, close, atr, sign):
    """Return {bar: level} for first closes beyond a twice-tested swing level."""
    edge = high if sign > 0 else -low
    c = close * sign
    n, hits, pivots = len(c), {}, []
    for t in range(10, n):
        p = t - 5
        window = edge[p - 5 : t + 1]
        if edge[p] < window.max():
            continue
        width = 0.5 * atr[t] * close[t]
        pivots = [q for q in pivots if t - q <= 120]
        for q in pivots:
            level = max(edge[p], edge[q])
            if p - q < 10 or not abs(edge[p] - edge[q]) <= width or c[q : t + 1].max() > level:
                continue
            ahead = np.flatnonzero(c[t + 1 : q + 121] > level)
            if ahead.size:
                b = t + 1 + ahead[0]
                hits[b] = min(hits.get(b, np.inf), level)
        pivots.append(p)
    return {b: v * sign for b, v in hits.items()}


def find_breaks(d: pd.DataFrame) -> pd.DataFrame:
    """Add <level>_<up|down> price columns (NaN = no break) and any_<side> flags."""
    by, g = d["symbol"], d.groupby("symbol", sort=False)
    for side, sign in (("up", 1), ("down", -1)):
        ok = d["move"] * sign > 0
        crossed = (d["close"] - d["sma_level"]) * sign > 0
        cross_any = crossed & ((d["prev"] - g["sma"].shift()) * sign <= 0)
        run = side_run(d["close"], d["sma"], by, sign)
        d[f"sma20_{side}"] = d["sma_level"].where(crossed & run & ok)
        edge = d["high"] if sign > 0 else -d["low"]
        top = edge.groupby(by).transform(lambda s: s.shift().rolling(55).max())
        beyond = d["close"] * sign > top
        recent = beyond.astype(float).groupby(by).transform(lambda s: s.shift().rolling(10).sum())
        d[f"high55_{side}"] = (top * sign).where(beyond & (recent == 0) & ok)
        zone = np.full(len(d), np.nan)
        for rows in g.indices.values():
            f = d.iloc[rows]
            hits = zone_levels(*(f[k].to_numpy() for k in ("high", "low", "close", "atr")), sign)
            for b, level in hits.items():
                zone[rows[b]] = level
        d[f"zone_{side}"] = pd.Series(zone, index=d.index).where(ok)
        d[f"any_{side}"] = cross_any | beyond | np.isfinite(zone)
        for k in (-2, -1, 1, 2):  # placebo lines; atr is prior-only
            line = d["sma"] * (1 + k * d["atr"])
            level = d["sma_level"] * (1 + k * d["atr"])
            hit = ((d["close"] - level) * sign > 0) & side_run(d["close"], line, by, sign) & ok
            d[f"placebo{k:+d}_{side}"] = level.where(hit & ~cross_any)
        d[f"gap_{side}"] = d["gap"] * sign >= GAP
        d[f"super_{side}"] = (d["body"] * sign >= BODY) & (d["vol_ratio"] >= HEAVY)
    return d


def eligible(d: pd.DataFrame, repairs: pd.DataFrame) -> pd.Series:
    """Rows allowed as events, controls and benchmark members."""
    event = d["stock_splits"].fillna(0) > 0
    keys = pd.MultiIndex.from_frame(repairs[["symbol", "date"]])
    event |= pd.MultiIndex.from_frame(d[["symbol", "date"]]).isin(keys)
    near = event.astype(float).groupby(d["symbol"]).transform(lambda s: s.rolling(21, 1).sum()) > 0
    day = d.groupby("date")["vol_ratio"].transform("median")
    count = d.groupby("date")["symbol"].transform("size")
    return (
        d["date"].between(START, END)
        & ~d["date"].isin(BAD_DATES)
        & (day >= 0.35)
        & (count >= 50)
        & (d["bar"] >= 120)
        & ~near
        & (d["turnover"] >= 1e7)
        & (d["vol_ratio"] > 0.02)
        & ((d["close"] / d["prev"] - 1).abs() <= 0.35)
    )


def load() -> pd.DataFrame:
    """Cleaned prices with features, breaks and eligibility."""
    daily = pd.read_parquet(SOURCE / "daily_clean.parquet")
    repairs = pd.read_csv(SOURCE / "price_adjustments.csv", parse_dates=["date"])
    d = find_breaks(add_features(daily))
    d["ok"] = eligible(d, repairs)
    return d
