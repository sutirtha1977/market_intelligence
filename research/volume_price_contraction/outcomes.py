"""What happened after each bar. The only module that reads future rows."""

from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from research.volume_price_contraction.features import Array, Bars
from research.volume_price_contraction.panel import Panel

CLASSES = (
    "no_expansion", "upside_expansion", "downside_expansion",
    "failed_upside", "failed_downside",
)


@dataclass(frozen=True)
class Outcomes:
    """Forward results for one window and horizon. NaN / -1 when not observable."""

    forward_return: Array  # %
    excess_return: Array  # % above the average eligible stock on the same date
    mfe: Array  # best high, %
    mae: Array  # worst low, %
    kind: Array  # index into CLASSES
    bars_to_break: Array
    volatility: Array  # later true range / baseline true range


def _future(x: Array, horizon: int) -> Array:
    """Rows t+1 .. t+horizon for every t that has them all."""
    return sliding_window_view(x[1:], horizon, axis=0)


def demean(values: Array, eligible: Array) -> Array:
    """Subtract the same-date mean of eligible stocks, removing market moves."""
    usable = np.where(eligible, values, np.nan)
    count = np.isfinite(usable).sum(axis=1, keepdims=True)
    total = np.nansum(usable, axis=1, keepdims=True)
    return usable - np.where(count > 0, total / np.maximum(count, 1), np.nan)


def compute_outcomes(
    panel: Panel, bars: Bars, features: dict[str, Array], horizon: int, multiple: float
) -> Outcomes:
    """Measure and classify the `horizon` bars after each signal bar.

    The range is the window high and low known at the signal. The first close
    outside it sets the direction. It is an expansion if price also travels
    `multiple` baseline true ranges past the edge and is still outside at the
    end of the horizon; otherwise the break failed.
    """
    shape = panel.close.shape
    size = shape[0] - horizon
    result = {
        name: np.full(shape, np.nan)
        for name in ("forward_return", "mfe", "mae", "bars_to_break", "volatility")
    }
    kind = np.full(shape, -1, dtype=np.int8)
    if size <= 0:
        return Outcomes(excess_return=np.full(shape, np.nan), kind=kind, **result)

    close = panel.close[:size]
    later_close = _future(panel.close, horizon)
    later_high, later_low = _future(panel.high, horizon), _future(panel.low, horizon)
    # Every later bar must have traded, or the outcome is not observable.
    seen = np.isfinite(later_close).all(axis=-1) & np.isfinite(close)
    seen &= ~_future(bars.broken, horizon).any(axis=-1)

    with np.errstate(invalid="ignore", divide="ignore"):
        end = later_close[..., -1]
        top, bottom = later_high.max(axis=-1), later_low.min(axis=-1)
        values = {
            "forward_return": (end / close - 1) * 100,
            "mfe": (top / close - 1) * 100,
            "mae": (bottom / close - 1) * 100,
            "volatility": np.mean(_future(bars.true_range, horizon), axis=-1)
            / features["baseline_tr"][:size],
        }
        high, low = features["window_high"][:size], features["window_low"][:size]
        above, below = later_close > high[..., None], later_close < low[..., None]
        broke = above | below
        first = np.where(broke.any(axis=-1), broke.argmax(axis=-1), horizon)
        index = np.minimum(first, horizon - 1)[..., None]
        broke_up = np.take_along_axis(above, index, axis=-1)[..., 0]
        step = multiple * features["baseline_tr"][:size] / 100 * close
        up_ok = (top >= high + step) & (end > high)
        down_ok = (bottom <= low - step) & (end < low)

    code = np.select(
        [first == horizon, broke_up & up_ok, broke_up, down_ok],
        [0, 1, 3, 2], default=4,
    )
    valid = seen & np.isfinite(features["baseline_tr"][:size]) & np.isfinite(high)
    for name, value in values.items():
        result[name][:size] = np.where(valid, value, np.nan)
    result["bars_to_break"][:size] = np.where(valid & (first < horizon), first + 1, np.nan)
    kind[:size] = np.where(valid, code, -1)
    return Outcomes(
        excess_return=demean(result["forward_return"], features["eligible"]),
        kind=kind, **result,
    )
