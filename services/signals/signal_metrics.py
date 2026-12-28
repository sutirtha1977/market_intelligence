"""Where each signal stands against its own bar and the latest daily close.

Everything is derived once, from the signal's high and low and the newest
daily bar that the query already returned. Nothing is recalculated from price
history.
"""

import numpy as np
import pandas as pd

ABOVE, WITHIN, BELOW, NO_DATA = "Above", "Within", "Below", "No data"
RANGE_STATUSES = (ABOVE, WITHIN, BELOW, NO_DATA)

# Most bullish first.
ZONES = (
    "10%+ above", "5–10% above", "0–5% above", "Within range",
    "0–5% below", "5–10% below", "10%+ below", NO_DATA,
)


def _positive(frame: pd.DataFrame, column: str) -> pd.Series:
    """A price column as floats. Missing and 0 (not yet computed) become NaN."""
    values = pd.to_numeric(frame[column], errors="coerce").astype(float)
    return values.where(values > 0)


def _side(close: pd.Series, average: pd.Series) -> np.ndarray:
    return np.select(
        [close.isna() | average.isna(), close >= average], [NO_DATA, ABOVE], BELOW
    )


def add_signal_metrics(signals: pd.DataFrame, decimals: int = 2) -> pd.DataFrame:
    """Return the signals with range status, thresholds and moving-average side.

    `distance_pct` is how far the close is beyond the signal range: positive
    above the high, negative below the low, 0 inside it. `outcome` reads the
    status against the signal's direction (a Sell wants the price below).
    """
    frame = signals.copy()
    # Signal prices are stored as 4-byte floats. Rounding to the market's stored
    # precision stops a close equal to the high from reading as above it.
    for column in ("daily_close", "signal_high", "signal_low", "signal_close"):
        if column in frame:
            frame[column] = pd.to_numeric(frame[column], errors="coerce").round(decimals)
    close = _positive(frame, "daily_close")
    high, low = _positive(frame, "signal_high"), _positive(frame, "signal_low")
    missing = close.isna() | high.isna() | low.isna()
    above, below = close > high, close < low

    frame["range_status"] = np.select([missing, above, below], [NO_DATA, ABOVE, BELOW], WITHIN)
    frame["distance_pct"] = np.select(
        [missing, above, below],
        [np.nan, (close / high - 1) * 100, (close / low - 1) * 100],
        0.0,
    )
    for name, base, factor in (
        ("high_5", high, 1.05), ("high_10", high, 1.10),
        ("low_5", low, 0.95), ("low_10", low, 0.90),
    ):
        frame[name] = (base * factor).round(decimals)

    frame["zone"] = np.select(
        [
            missing,
            close >= frame["high_10"], close >= frame["high_5"], above,
            close <= frame["low_10"], close <= frame["low_5"], below,
        ],
        [
            NO_DATA, "10%+ above", "5–10% above", "0–5% above",
            "10%+ below", "5–10% below", "0–5% below",
        ],
        "Within range",
    )
    sell = frame["scanner_bias"] == "Sell"
    frame["outcome"] = np.select(
        [missing, (above & ~sell) | (below & sell), (below & ~sell) | (above & sell)],
        [NO_DATA, "With signal", "Against signal"],
        "In range",
    )
    for length in (20, 50):
        frame[f"sma{length}_side"] = _side(close, _positive(frame, f"daily_sma_{length}"))

    entry = _positive(frame, "signal_close")
    frame["since_pct"] = (close / entry - 1) * 100
    if "daily_date" in frame:
        frame["daily_date"] = pd.to_datetime(frame["daily_date"])
    return frame
