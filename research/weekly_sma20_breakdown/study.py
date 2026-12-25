"""Find breakdowns and classify the next five weekly closes."""

import numpy as np
import pandas as pd

from research.weekly_sma20_breakdown.data import SMA_PERIOD, valid_bars

HORIZONS = (1, 2, 3, 4, 5)
CATEGORIES = ("Within", "Below", "Above")
KEY = ["symbol_id", "date"]


def add_context(bars: pd.DataFrame) -> pd.DataFrame:
    """Add everything known at each bar's close, plus the breakdown flag."""
    bars = bars.drop_duplicates(KEY, keep="last").sort_values(KEY, ignore_index=True)
    stock = bars.groupby("symbol_id", sort=False)
    gap = stock["date"].diff().dt.days
    bars["valid"] = valid_bars(bars)
    bars["previous_close"] = stock["close"].shift(1)
    bars["previous_sma_20"] = stock["sma_20"].shift(1)
    bars["previous_valid"] = stock["valid"].shift(1, fill_value=False)
    bars["adjacent"] = gap == 7
    # Two SMAs use 21 bars. If any two of those overlap, both averages are wrong.
    bars["overlap"] = (
        (gap < 7).groupby(bars["symbol_id"])
        .transform(lambda x: x.rolling(SMA_PERIOD, min_periods=1).max()).astype(bool)
    )
    bars["breakdown"] = (
        (bars["sma_20"] > 0) & (bars["previous_sma_20"] > 0)  # warm-up is stored as 0
        & (bars["previous_close"] >= bars["previous_sma_20"]) & (bars["close"] < bars["sma_20"])
    )
    bars["change_pct"] = (bars["close"] / bars["previous_close"] - 1) * 100
    return bars


def add_outcomes(bars: pd.DataFrame) -> pd.DataFrame:
    """Add the next five closes and their class. The only code that looks ahead.

    The k-th bar counts only when it starts exactly k weeks later. A missing
    week is never replaced by a later one.
    """
    stock = bars.groupby("symbol_id", sort=False)
    columns = {}
    for k in HORIZONS:
        on_time = (stock["date"].shift(-k) - bars["date"]).dt.days == 7 * k
        close = stock["close"].shift(-k).where(on_time & stock["valid"].shift(-k, fill_value=False))
        columns[f"close_{k}w"] = close
        columns[f"class_{k}w"] = pd.Series(
            np.select(
                [close.isna(), close < bars["low"], close > bars["high"]],
                ["", "Below", "Above"], default="Within"),
            index=bars.index,
        ).replace("", None)
    return bars.assign(**columns)


def select_signals(
    bars: pd.DataFrame, label: str = "Closes below SMA 20 after a close at or above it"
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Usable rows flagged `breakdown`, and how many were set aside for each reason."""
    signals = bars[bars["breakdown"]].copy()
    counts = {label: len(signals)}
    signals["ohlc_ok"] = signals["valid"] & signals["previous_valid"]
    signals["clean"] = ~signals["overlap"]
    for reason, ok in (
        ("Excluded: overlapping weekly bars distort the SMA 20", "clean"),
        ("Excluded: the week before is missing", "adjacent"),
        ("Excluded: invalid OHLC in either week", "ohlc_ok"),
    ):
        counts[reason] = int((~signals[ok]).sum())
        signals = signals[signals[ok]]
    counts["Signals used"] = len(signals)
    signals = signals.copy()
    since = signals.groupby("symbol_id")["date"].diff().dt.days / 7
    signals["weeks_since_previous_signal"] = since
    return signals, counts


def summarize(rows: pd.DataFrame, intervals: bool = False) -> pd.DataFrame:
    """Counts and percentages per horizon.

    Intervals treat each calendar quarter as one observation, because stocks
    fall together and neighbouring five-week windows overlap.
    """
    table = []
    for k in HORIZONS:
        seen = rows[rows[f"class_{k}w"].notna()]
        n = len(seen)
        row: dict[str, float] = {"weeks": k, "signals": len(rows), "valid": n}
        quarter = seen["date"].dt.to_period("Q")
        for name in CATEGORIES:
            hit = (seen[f"class_{k}w"] == name).astype(float)
            share = hit.mean() if n else np.nan
            row[f"{name.lower()}_count"] = int(hit.sum())
            row[f"{name.lower()}_%"] = share * 100
            if intervals and n:
                error = (hit - share).groupby(quarter).sum()
                margin = 196 * np.sqrt((error**2).sum() * len(error) / max(len(error) - 1, 1)) / n
                row[f"{name.lower()}_margin"] = margin
        change = (seen[f"close_{k}w"] / seen["close"] - 1) * 100
        row["median_change_%"] = change.median()
        row["closed_lower_%"] = (change < 0).mean() * 100 if n else np.nan
        table.append(row)
    return pd.DataFrame(table)


def non_overlapping(signals: pd.DataFrame) -> pd.DataFrame:
    """Per stock, skip signals inside the five weeks after the last one kept."""
    keep = []
    for _, dates in signals.groupby("symbol_id")["date"]:
        last = None
        for index, day in dates.items():
            if last is None or (day - last).days > 7 * max(HORIZONS):
                keep.append(index)
                last = day
    return signals.loc[keep].sort_index()


def robustness(signals: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The same table on stricter subsets, to show whether choices matter."""
    path = signals[[f"close_{k}w" for k in HORIZONS]]
    steps = pd.concat([signals["previous_close"], signals["close"], path], axis=1).ffill(axis=1)
    jump = (steps.pct_change(axis=1).abs() > 0.4).any(axis=1)
    quiet = (signals["volume"].fillna(0) == 0) | (signals["high"] <= signals["low"])
    return {
        "All signals": signals,
        "No overlapping five-week windows": non_overlapping(signals),
        "Without zero-volume or zero-range signal weeks": signals[~quiet],
        "Without weekly moves above 40%": signals[~jump],
        "All five weeks available": signals[path.notna().all(axis=1)],
    }


def comparisons(bars: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Ordinary weeks classified the same way, for context."""
    usable = bars[
        (bars["sma_20"] > 0) & (bars["previous_sma_20"] > 0) & ~bars["overlap"]
        & bars["adjacent"] & bars["valid"] & bars["previous_valid"]
    ]
    falling = (usable["change_pct"] < 0) & ~usable["breakdown"]
    return {
        "Every week": usable,
        "Weeks that fell without a breakdown": usable[falling],
    }


def analyse(bars: pd.DataFrame) -> dict:
    """Run the whole study on one set of weekly bars."""
    full = add_outcomes(add_context(bars))
    signals, counts = select_signals(full)
    symbols = []
    for symbol, rows in signals.groupby("symbol"):
        symbols.append(summarize(rows).assign(symbol=symbol))
    period = (signals["date"].dt.year // 5 * 5).astype(int)
    return {
        "signals": signals,
        "counts": counts,
        "summary": summarize(signals, intervals=True),
        "robustness": {k: summarize(v) for k, v in robustness(signals).items()},
        "comparisons": {k: summarize(v) for k, v in comparisons(full).items()},
        "periods": {f"{y}-{y + 4}": summarize(r) for y, r in signals.groupby(period)},
        "symbols": pd.concat(symbols, ignore_index=True) if symbols else pd.DataFrame(),
        "repeat_signals": int((signals["weeks_since_previous_signal"] <= max(HORIZONS)).sum()),
    }
