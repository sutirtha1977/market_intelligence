"""Signal identification. Nothing here reads a bar dated after the row being tested."""

import numpy as np
import pandas as pd

# A date is a market session when at least this share of the usual number of
# stocks traded. "Usual" is the median of the preceding dates, so no future data.
SESSION_SHARE = 0.5
SESSION_WINDOW = 60
BREAK_MOVE = 0.35  # one-bar move that suggests an unadjusted split or bad price


def market_calendar(prices: pd.DataFrame) -> tuple[pd.DatetimeIndex, pd.DatetimeIndex]:
    """Return (market sessions, rejected dates that had some traded bars)."""
    traded = prices[(prices["volume"] > 0) & (prices["close"] > 0)]
    counts = traded.groupby("date").size().sort_index()
    usual = counts.rolling(SESSION_WINDOW, min_periods=1).median()
    keep = counts >= SESSION_SHARE * usual
    return pd.DatetimeIndex(counts[keep].index), pd.DatetimeIndex(counts[~keep].index)


def prepare(prices: pd.DataFrame, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """Add session numbers, previous-session values and the three conditions.

    `prices` holds one row per (symbol_id, date). "Previous trading day" is the
    previous market session; a stock with no bar that day cannot be tested.
    """
    if prices.duplicated(["symbol_id", "date"]).any():
        raise ValueError("Duplicate (symbol_id, date) rows in the price data")
    bars = prices.sort_values(["symbol_id", "date"]).reset_index(drop=True)

    by_symbol = bars.groupby("symbol_id", sort=False)
    move = bars["close"] / by_symbol["close"].shift().replace(0, np.nan) - 1
    bars["price_break"] = move.abs() > BREAK_MOVE

    # The band recomputed from close, only to check the stored indicator.
    rolling = bars.groupby("symbol_id", sort=False)["close"].rolling(20)
    bars["bb_check"] = (
        rolling.mean() + 2 * rolling.std(ddof=0)
    ).reset_index(level=0, drop=True)

    number = pd.Series(np.arange(len(sessions)), index=sessions)
    bars["session"] = bars["date"].map(number)
    bars = bars[bars["session"].notna()].copy()
    bars["session"] = bars["session"].astype("int64")

    previous = bars[["symbol_id", "session", "volume", "deliv_per"]].rename(
        columns={"volume": "prev_volume", "deliv_per": "prev_deliv_per"}
    )
    previous["session"] += 1
    bars = bars.merge(previous, on=["symbol_id", "session"], how="left", validate="one_to_one")

    bars["has_band"] = (bars["close"] > 0) & (bars["bb_upper"] > 0)
    bars["has_volume"] = (bars["volume"] > 0) & (bars["prev_volume"] > 0)
    bars["has_delivery"] = bars["deliv_per"].between(0, 100, inclusive="right") & bars[
        "prev_deliv_per"
    ].between(0, 100, inclusive="right")

    bars["c_band"] = bars["has_band"] & (bars["close"] > bars["bb_upper"])
    bars["c_volume"] = bars["has_volume"] & (bars["volume"] > bars["prev_volume"])
    bars["c_delivery"] = bars["has_delivery"] & (bars["deliv_per"] > bars["prev_deliv_per"])

    # Every comparison is made on stock-days where all inputs exist.
    bars["eligible"] = bars["has_band"] & bars["has_volume"] & bars["has_delivery"]
    bars["signal"] = bars["eligible"] & bars["c_band"] & bars["c_volume"] & bars["c_delivery"]
    return bars


def exclusion_counts(bars: pd.DataFrame) -> pd.DataFrame:
    """Why price-qualifying stock-days could not be tested or did not qualify."""
    above = bars[bars["c_band"]]
    no_previous = above["prev_volume"].isna()
    no_volume = ~no_previous & ~above["has_volume"]
    with_volume = above[above["has_volume"]]
    passing = with_volume[with_volume["c_volume"]]
    rows = [
        ("Stock-days with close above the upper band", len(above)),
        ("  excluded: no bar on the previous session", int(no_previous.sum())),
        ("  excluded: zero volume on either day", int(no_volume.sum())),
        ("  failed: volume not higher", int((~with_volume["c_volume"]).sum())),
        ("Passed band and volume", len(passing)),
        ("  excluded: delivery % missing on either day", int((~passing["has_delivery"]).sum())),
        ("  failed: delivery % not higher",
         int((passing["has_delivery"] & ~passing["c_delivery"]).sum())),
        ("Signals", int(bars["signal"].sum())),
    ]
    return pd.DataFrame(rows, columns=["step", "count"])
