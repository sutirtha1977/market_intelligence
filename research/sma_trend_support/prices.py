"""Clean Yahoo daily prices and build complete weekly and monthly bars.

Prices are adjusted for splits, bonuses and demergers, not for dividends, so the
averages match an ordinary price chart. `total` is the dividend-adjusted close,
used only for returns.
"""

from pathlib import Path

import pandas as pd

DATA = Path(__file__).parent / "data"
AS_OF = pd.Timestamp("2026-12-29")  # last finished session when the study ran

# An opening gap this large is beyond NSE's normal opening limits, so it marks a
# split, bonus, demerger or scale error that Yahoo did not adjust.
GAP_DOWN, GAP_UP = -0.22, 0.30
# Unadjusted actions the gap rule cannot see: the ratio to apply to earlier prices.
MANUAL = {
    ("ADANIENT", "2015-06-03"): "close",  # ports, power and transmission demerger
    ("BAJAJ-AUTO", "2008-05-26"): "close",  # Bajaj Auto demerger
    ("CONCOR", "2025-01-01"): "open",  # 1:4 bonus applied only from this date
    ("UPL", "2004-01-23"): "close",  # scale error in the source
}
# Shares cancelled in insolvency: earlier prices belong to a different equity base.
START = {"PATANJALI": "2020-01-27"}


def clean_daily(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return cleaned daily bars and a log of every rescaling applied."""
    d = raw[(raw["volume"] > 0) & (raw["date"] <= AS_OF)].sort_values(["symbol", "date"]).copy()
    for symbol, start in START.items():
        d = d[(d["symbol"] != symbol) | (d["date"] >= start)]
    d["high"] = d[["open", "high", "low", "close"]].max(axis=1)
    d["low"] = d[["open", "high", "low", "close"]].min(axis=1)
    prev = d.groupby("symbol")["close"].shift()
    gap = d["open"] / prev - 1
    ratio = pd.Series(1.0, index=d.index)
    hit = (gap < GAP_DOWN) | (gap > GAP_UP)
    # A bad open alone is not a rescaling: the close must have moved the same way.
    move = d["close"] / prev - 1
    hit &= (move * gap > 0) & (move.abs() > 0.15)
    ratio[hit] = (d["open"] / prev)[hit]
    for (symbol, day), field in MANUAL.items():
        row = (d["symbol"] == symbol) & (d["date"] == day)
        ratio[row] = (d[field] / prev)[row]
    log = d.loc[ratio != 1, ["symbol", "date", "open", "close"]].assign(
        previous_close=prev[ratio != 1], ratio=ratio[ratio != 1]
    )
    # Multiply each bar by every later ratio.
    later = ratio.groupby(d["symbol"]).transform(lambda s: s[::-1].cumprod()[::-1] / s)
    for column in ("open", "high", "low", "close", "adj_close"):
        d[column] = d[column] * later
    return d.rename(columns={"adj_close": "total"}), log


def make_bars(daily: pd.DataFrame, freq: str, complete: bool = True) -> pd.DataFrame:
    """Aggregate to Monday-Friday weeks ("W") or calendar months ("M")."""
    period = daily["date"].dt.to_period("W-SUN" if freq == "W" else "M")
    bars = daily.groupby(["symbol", period]).agg(
        date=("date", "last"),
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        total=("total", "last"),
        total_open=("total_open", "first"),
        volume=("volume", "sum"),
    )
    bars.index.names = ["symbol", "period"]
    bars = bars.reset_index()
    if complete:
        bars = bars[bars["period"] < AS_OF.to_period("W-SUN" if freq == "W" else "M")]
    return bars


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return cleaned daily prices and the adjustment log."""
    daily, log = clean_daily(pd.read_parquet(DATA / "yahoo_1d.parquet"))
    daily["total_open"] = daily["open"] * daily["total"] / daily["close"]
    return daily, log


def members() -> pd.DataFrame:
    """NIFTY 200 membership and industry, from NSE on 30 Dec 2026."""
    frame = pd.read_csv(DATA / "nifty200_members.csv")
    frame.columns = ["company", "sector", "symbol", "series", "isin"]
    return frame.set_index("symbol")
