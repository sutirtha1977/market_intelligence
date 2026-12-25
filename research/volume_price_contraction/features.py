"""Contraction measurements. Every value at row t uses rows <= t only.

`w` is the recent window ending at t. `b` is the baseline: the b bars that end
just before the window. Ratios are recent / baseline, so below 1 is contraction.
"""

import warnings
from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from research.volume_price_contraction.config import ResearchConfig
from research.volume_price_contraction.panel import Panel

Array = np.ndarray
BARS_PER_DAY = {"1d": 1, "1wk": 5, "1mo": 21}
MIN_VALID = 0.6  # share of a window needed before a statistic is reported


# ---------------------------------------------------------------- rolling helpers

def lag(x: Array, bars: int) -> Array:
    """Shift down by `bars`, filling with NaN."""
    if bars == 0:
        return x
    out = np.full_like(x, np.nan, dtype=float)
    out[bars:] = x[:-bars]
    return out


def rolling(x: Array, window: int, statistic: str) -> Array:
    """NaN-aware trailing statistic: mean, median, std, max, min or count."""
    out = np.full(x.shape, np.nan)
    if len(x) < window:
        return out
    view = sliding_window_view(x, window, axis=0)
    valid = np.isfinite(view).sum(axis=-1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN windows
        value = (
            valid.astype(float) if statistic == "count"
            else getattr(np, f"nan{statistic}")(view, axis=-1)
        )
    if statistic != "count":
        value[valid < max(1, np.ceil(MIN_VALID * window))] = np.nan
    out[window - 1:] = value
    return out


def ratio(a: Array, b: Array) -> Array:
    """a / b, NaN where the baseline is not positive."""
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(b > 0, a / b, np.nan)


def rolling_slope(x: Array, window: int) -> Array:
    """OLS trend: fitted change across the window as a share of its mean."""
    out = np.full(x.shape, np.nan)
    if len(x) < window:
        return out
    view = sliding_window_view(x, window, axis=0)
    ok = np.isfinite(view)
    n = ok.sum(axis=-1)
    time = np.arange(window, dtype=float)
    y = np.where(ok, view, 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        t_mean, y_mean = (ok * time).sum(-1) / n, y.sum(-1) / n
        cov = (y * time).sum(-1) - n * t_mean * y_mean
        var = (ok * time**2).sum(-1) - n * t_mean**2
        slope = cov / var * (window - 1) / np.abs(y_mean)
    slope[n < max(3, np.ceil(MIN_VALID * window))] = np.nan
    out[window - 1:] = slope
    return out


def streak(condition: Array) -> Array:
    """Consecutive True rows ending at each row."""
    out = np.zeros(condition.shape)
    run = np.zeros(condition.shape[1])
    for t, row in enumerate(condition):
        run = np.where(row, run + 1, 0)
        out[t] = run
    return out


# ---------------------------------------------------------------- per-bar inputs

@dataclass(frozen=True)
class Bars:
    """Per-bar quantities shared by every window. All moves are % of prior close."""

    volume: Array
    turnover: Array
    ret: Array
    range: Array
    true_range: Array
    body: Array
    wick: Array
    traded: Array
    broken: Array


def compute_bars(panel: Panel, config: ResearchConfig) -> Bars:
    """Derive per-bar measurements."""
    filled = panel.close.copy()
    for t in range(1, len(filled)):  # carry the last traded close over gaps
        filled[t] = np.where(np.isfinite(filled[t]), filled[t], filled[t - 1])
    previous = lag(filled, 1)
    high, low = panel.high, panel.low
    true_range = np.fmax(high - low, np.fmax(np.abs(high - previous), np.abs(low - previous)))
    body = np.abs(panel.close - panel.open)
    ret = panel.close / previous - 1
    return Bars(
        volume=panel.volume,
        turnover=panel.volume * panel.raw_close,
        ret=ret,
        range=(high - low) / previous * 100,
        true_range=true_range / previous * 100,
        body=body / previous * 100,
        wick=(high - low - body) / previous * 100,
        traded=np.isfinite(panel.close),
        broken=np.abs(ret) > config.max_abs_return,
    )


# ---------------------------------------------------------------- windows

def window_features(
    panel: Panel, bars: Bars, w: int, b: int, config: ResearchConfig
) -> dict[str, Array]:
    """All contraction and quality measurements for one window size."""
    f: dict[str, Array] = {}

    def recent(x: Array, stat: str = "mean") -> Array:
        return rolling(x, w, stat)

    def base(x: Array, stat: str = "mean") -> Array:
        return lag(rolling(x, b, stat), w)

    # A. Volume contraction
    v = bars.volume
    volume_base = base(v)
    f["volume_ratio"] = ratio(recent(v), volume_base)
    f["volume_ratio_equal"] = ratio(recent(v), lag(recent(v), w))
    f["volume_ratio_sma20"] = ratio(recent(v), rolling(v, 20, "mean"))
    f["volume_ratio_sma50"] = ratio(recent(v), rolling(v, 50, "mean"))
    f["volume_median_ratio"] = ratio(recent(v, "median"), base(v, "median"))
    f["volume_slope"] = rolling_slope(v, w)
    f["volume_cv"] = ratio(recent(v, "std"), recent(v))
    low_volume = np.where(bars.traded, v < base(v, "median"), np.nan)
    f["volume_low_share"] = recent(low_volume)
    f["volume_down_streak"] = streak(v < lag(v, 1))

    # B. Price contraction
    for name in ("range", "true_range", "body", "wick"):
        f[f"{name}_ratio"] = ratio(recent(getattr(bars, name)), base(getattr(bars, name)))
    f["body_median_ratio"] = ratio(recent(bars.body, "median"), base(bars.body, "median"))
    small = np.where(bars.traded, bars.body < 0.5 * base(bars.body), np.nan)
    f["small_body_share"] = recent(small)
    narrow = np.where(bars.traded, bars.range < base(bars.range, "median"), np.nan)
    f["range_low_share"] = recent(narrow)
    high, low = recent(panel.high, "max"), recent(panel.low, "min")
    width = ratio(high - low, low) * 100
    f["width"] = width
    f["width_ratio"] = ratio(width, lag(width, w))
    f["return_std_ratio"] = ratio(recent(bars.ret, "std"), base(bars.ret, "std"))
    absolute = np.abs(bars.ret)
    f["abs_return_ratio"] = ratio(recent(absolute), base(absolute))
    f["range_slope"] = rolling_slope(bars.range, w)
    f["true_range_slope"] = rolling_slope(bars.true_range, w)
    f["abs_return_slope"] = rolling_slope(absolute, w)
    f["range_down_streak"] = streak(bars.range < lag(bars.range, 1))

    # C. Joint
    f["joint_ratio"] = np.sqrt(f["volume_ratio"] * f["true_range_ratio"])
    f["relative_contraction"] = ratio(f["volume_ratio"], f["range_ratio"])
    f["persistence"] = np.minimum(f["volume_low_share"], f["range_low_share"])

    # Quality: price behaviour
    f["baseline_tr"] = base(bars.true_range)
    f["window_high"], f["window_low"] = high, low
    start = lag(panel.close, w)
    f["window_return"] = (panel.close / start - 1) * 100
    # Drift in units of normal movement, so volatile stocks are not penalized.
    f["drift"] = ratio(f["window_return"], f["baseline_tr"] * np.sqrt(w))
    f["close_position"] = ratio(panel.close - low, high - low)
    half = max(1, w // 2)
    f["higher_lows"] = (
        rolling(panel.low, half, "min") - lag(rolling(panel.low, w - half, "min"), half)
    ) / panel.close * 100
    f["support_margin"] = (low / lag(rolling(panel.low, b, "min"), w) - 1) * 100

    # Quality: selling pressure
    down, up = bars.ret < 0, bars.ret > 0
    down_volume, up_volume = np.where(down, v, np.nan), np.where(up, v, np.nan)
    f["down_volume_ratio"] = ratio(_sparse_mean(down_volume, w), lag(_sparse_mean(down_volume, b), w))
    f["up_volume_ratio"] = ratio(_sparse_mean(up_volume, w), lag(_sparse_mean(up_volume, b), w))
    share = np.where(bars.traded, np.where(down, v, 0.0), np.nan)
    f["down_volume_share"] = ratio(recent(share), recent(v))
    f["down_volume_shift"] = f["down_volume_share"] - ratio(base(share), volume_base)
    down_range, up_range = np.where(down, bars.range, np.nan), np.where(up, bars.range, np.nan)
    f["down_range_ratio"] = ratio(_sparse_mean(down_range, w), lag(_sparse_mean(down_range, b), w))
    f["up_range_ratio"] = ratio(_sparse_mean(up_range, w), lag(_sparse_mean(up_range, b), w))

    # Quality: relative strength
    index = panel.benchmark[:, None]
    index_return = np.broadcast_to((index / lag(index, w) - 1) * 100, panel.close.shape)
    f["excess_return"] = f["window_return"] - index_return
    f["stored_rs_gap"] = panel.rs - panel.rs_ma

    # Universe: known at t
    coverage = rolling(np.where(bars.traded, 1.0, np.nan), w + b, "count") / (w + b)
    breaks = rolling(bars.broken.astype(float), w + b, "max")
    turnover = base(bars.turnover, "median")
    f["median_turnover"] = turnover
    f["eligible"] = (
        (coverage >= config.min_coverage) & (breaks == 0) & bars.traded
        & (panel.raw_close >= config.min_price)
        & (turnover >= config.min_median_turnover * BARS_PER_DAY[panel.timeframe])
        & np.isfinite(f["volume_ratio"]) & np.isfinite(f["true_range_ratio"])
    )
    return f


def _sparse_mean(x: Array, window: int) -> Array:
    """Mean over up-days or down-days only, needing at least one such bar."""
    total, count = np.nancumsum(x, axis=0), np.cumsum(np.isfinite(x), axis=0, dtype=float)
    zeros = np.zeros((1, x.shape[1]))
    total, count = np.vstack([zeros, total]), np.vstack([zeros, count])
    out = np.full(x.shape, np.nan)
    if len(x) >= window:
        out[window - 1:] = ratio(total[window:] - total[:-window], count[window:] - count[:-window])
    return out
