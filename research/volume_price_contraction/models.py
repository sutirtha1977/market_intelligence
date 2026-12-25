"""Research models. Each returns a boolean (dates, symbols) mask of states."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from research.volume_price_contraction.config import ResearchConfig
from research.volume_price_contraction.features import Array, compute_bars, window_features
from research.volume_price_contraction.panel import Panel, last_day


@dataclass(frozen=True)
class Params:
    """Window and thresholds of a contraction rule."""

    window: int
    volume: float
    price: float

    def __str__(self) -> str:
        return f"w={self.window}, volume<{self.volume:.2f}, price<{self.price:.2f}"


MODEL_NAMES = {
    "A": "Volume contraction only",
    "B": "Price contraction only",
    "C": "Volume + price",
    "D": "C + stable price",
    "E": "C + relative strength",
    "F": "C + lighter selling volume",
    "G": "C + weekly contraction",
    "G+": "C + weekly and monthly contraction",
    "M3": "C, volume falling faster than range",
    "M4": "Negative slopes (volume, range, TR, |return|)",
    "M5": "C + persistent (60% of bars)",
    "M5s": "Strictly falling volume and range (3 bars)",
}


def higher_timeframe_contraction(
    daily: Panel, higher: Panel, window: int, baseline: int, config: ResearchConfig
) -> Array:
    """Was the last *finished* higher-timeframe bar in contraction, per daily bar."""
    features = window_features(higher, compute_bars(higher, config), window, baseline, config)
    state = (features["volume_ratio"] < 1) & (features["true_range_ratio"] < 1)
    done = last_day(higher.dates, higher.timeframe)
    position = np.searchsorted(done, daily.dates, side="right") - 1
    column = pd.Index(higher.symbol_ids).get_indexer(daily.symbol_ids)
    out = state[np.maximum(position, 0)][:, np.maximum(column, 0)]
    return out & (position >= 0)[:, None] & (column >= 0)[None, :]


def model_states(
    f: dict[str, Array], params: Params, context: dict[str, Array] | None = None
) -> dict[str, Array]:
    """Evaluate every model at one set of thresholds.

    A and B are exclusive ("only"), so the comparison with C is clean. The
    added conditions of D to G use natural cut points and are never tuned.
    """
    context = context or {}
    ok = f["eligible"]
    volume = ok & (f["volume_ratio"] < params.volume)
    price = ok & (f["true_range_ratio"] < params.price) & (f["range_ratio"] < 1)
    both = volume & price
    states = {
        "A": volume & ~price,
        "B": price & ~volume,
        "C": both,
        "D": both & (np.abs(f["drift"]) < 0.5) & (f["support_margin"] >= 0),
        "E": both & (f["excess_return"] > 0),
        "F": both & (f["down_volume_shift"] < 0),
        "M3": both & (f["relative_contraction"] < 1),
        "M4": ok & (f["volume_slope"] < 0) & (f["range_slope"] < 0)
        & (f["true_range_slope"] < 0) & (f["abs_return_slope"] < 0),
        "M5": both & (f["persistence"] >= 0.6),
        "M5s": ok & (f["volume_down_streak"] >= 3) & (f["range_down_streak"] >= 3),
    }
    if "weekly" in context:
        states["G"] = both & context["weekly"]
        if "monthly" in context:
            states["G+"] = states["G"] & context["monthly"]
    return states


def onsets(state: Array, cooldown: int) -> Array:
    """First bar of each episode; a new one needs `cooldown` bars outside the state.

    A stock that stays contracted for two weeks is one event, not ten.
    """
    out = np.zeros_like(state)
    wait = np.zeros(state.shape[1], dtype=int)
    for t, row in enumerate(state):
        fire = row & (wait <= 0)
        out[t] = fire
        wait = np.where(fire | row, cooldown, wait - 1)
    return out
