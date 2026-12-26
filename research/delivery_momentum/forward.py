"""Forward-looking measurement. The only module that reads bars after the signal day.

Primary entry is the next session's open, because delivery % is published after
the close. "close_" columns measure from the signal day's close for comparison.
"""

import numpy as np
import pandas as pd

HORIZONS = (1, 3, 5, 10, 20)


def measure(bars: pd.DataFrame, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """One row per qualifying day with ret, up, mfe, mae (all %) for each horizon."""
    ids = np.unique(bars["symbol_id"])
    column = np.searchsorted(ids, bars["symbol_id"])
    row = bars["session"].to_numpy()
    shape = (len(sessions) + max(HORIZONS) + 1, len(ids))

    def grid(values, fill=np.nan):
        out = np.full(shape, fill, dtype=float)
        out[row, column] = values
        return out

    opens = grid(bars["open"].where(bars["open"] > 0))
    highs = grid(bars["high"].where(bars["high"] > 0))
    lows = grid(bars["low"].where(bars["low"] > 0))
    closes = grid(bars["close"])
    breaks = grid(bars["price_break"].astype(float), 0.0)

    keep = bars["qualifying"].to_numpy()
    out = bars[keep].copy()
    t, s = row[keep], column[keep]
    close = out["close"].to_numpy()
    entry = opens[t + 1, s]
    out["entry_open"] = entry
    out["locked_entry"] = highs[t + 1, s] == lows[t + 1, s]

    high = np.full(len(out), np.nan)
    low = np.full(len(out), np.nan)
    broken = np.zeros(len(out), dtype=bool)
    for k in range(1, max(HORIZONS) + 1):
        high = np.fmax(high, highs[t + k, s])
        low = np.fmin(low, lows[t + k, s])
        broken |= breaks[t + k, s] > 0
        if k not in HORIZONS:
            continue
        future = np.where(broken, np.nan, closes[t + k, s])
        for prefix, base in (("", entry), ("close_", close)):
            ret = (future / base - 1) * 100
            out[f"{prefix}ret_{k}"] = ret
            out[f"{prefix}up_{k}"] = np.where(np.isnan(ret), np.nan, (ret > 0).astype(float))
        valid = ~np.isnan(out[f"ret_{k}"].to_numpy())
        out[f"mfe_{k}"] = np.where(valid, (high / entry - 1) * 100, np.nan)
        out[f"mae_{k}"] = np.where(valid, (low / entry - 1) * 100, np.nan)
    return out


def add_excess(days: pd.DataFrame) -> pd.DataFrame:
    """Difference from the average of all qualifying days on the same date."""
    for prefix in ("", "close_"):
        for n in HORIZONS:
            for kind in ("up", "ret"):
                name = f"{prefix}{kind}_{n}"
                days[f"x_{name}"] = days[name] - days.groupby("date")[name].transform("mean")
    return days


def simulate(bars: pd.DataFrame, sessions: pd.DatetimeIndex, keep: np.ndarray,
             exits: list[tuple[float, float | None, int]]):
    """Gross % result of each kept day under each (target, stop, days) exit rule.

    Buy at the next open. A day that reaches both stop and target counts as the stop.
    A gap beyond either level fills at the open. NaN where the path is incomplete.
    """
    ids = np.unique(bars["symbol_id"])
    column = np.searchsorted(ids, bars["symbol_id"])
    row = bars["session"].to_numpy()
    longest = max(days for _, _, days in exits)
    shape = (len(sessions) + longest + 1, len(ids))

    def grid(values, fill=np.nan):
        out = np.full(shape, fill, dtype=np.float32)
        out[row, column] = values
        return out

    prices = {name: grid(bars[name].where(bars[name] > 0)) for name in ("open", "high", "low")}
    prices["close"] = grid(bars["close"])
    breaks = grid(bars["price_break"].astype(float), 0.0)
    t, s = row[keep], column[keep]
    entry = prices["open"][t + 1, s].astype(float)
    path = {name: np.column_stack([values[t + k, s] for k in range(1, longest + 1)])
            for name, values in prices.items()}
    broken = np.column_stack([breaks[t + k, s] > 0 for k in range(1, longest + 1)])
    change = {name: (values / entry[:, None] - 1) * 100 for name, values in path.items()}

    for target, stop, days in exits:
        result = np.full(len(t), np.nan)
        open_trade = ~np.isnan(entry)
        for k in range(days):
            op, hi, lo, cl = (change[n][:, k] for n in ("open", "high", "low", "close"))
            open_trade &= ~broken[:, k]
            stopped = np.zeros(len(t), dtype=bool)
            if stop:
                stopped = open_trade & (lo <= -stop)
                result[stopped] = np.minimum(op[stopped], -stop)
            won = open_trade & ~stopped & (hi >= target)
            result[won] = np.maximum(op[won], target)
            open_trade &= ~(stopped | won)
            if k == days - 1:
                result[open_trade] = cl[open_trade]
        yield (target, stop, days), result
