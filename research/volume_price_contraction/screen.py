"""List stocks in contraction on a past or current date. Research use only."""

import numpy as np
import pandas as pd

from research.volume_price_contraction.config import ResearchConfig
from research.volume_price_contraction.features import compute_bars, window_features
from research.volume_price_contraction.models import Params, model_states
from research.volume_price_contraction.panel import Panel
from research.volume_price_contraction.score import (
    LABELS,
    classify,
    combine,
    component_scores,
    equal_weights,
)


def screen(panel: Panel, params: Params, config: ResearchConfig) -> pd.DataFrame:
    """Every eligible stock on the panel's last bar with volume or price contracting.

    The score is equal-weighted and describes the degree of contraction. It is
    not a forecast and no label is a buy signal.
    """
    settings = config.timeframes[panel.timeframe]
    window, baseline = params.window, settings.baseline(params.window)
    if len(panel.dates) < window + baseline:
        raise ValueError(
            f"{window + baseline} completed {panel.timeframe} bars are needed, "
            f"{len(panel.dates)} available"
        )
    bars = compute_bars(panel, config)
    f = window_features(panel, bars, window, baseline, config)
    states = model_states(f, params)
    active = states["A"] | states["B"] | states["C"]
    components = component_scores(f)
    score, label = combine(components, equal_weights()), classify(f, params)
    columns = np.flatnonzero(active[-1])

    rows = []
    for s in columns:
        # Walk back to the first bar of the current run.
        run = active[:, s][::-1]
        length = len(run) if run.all() else int(np.argmin(run))
        begin = max(0, len(run) - length - window + 1)
        now = {name: float(value[-1, s]) for name, value in f.items() if name != "eligible"}
        recent, earlier = panel.volume[-window:, s], panel.volume[-window - baseline:-window, s]
        rows.append({
            "symbol": panel.symbols[s], "name": panel.names[s],
            "signal_date": panel.dates[-1].date(), "timeframe": panel.timeframe,
            "contraction_start": panel.dates[begin].date(), "bars_in_contraction": length + window - 1,
            "close": panel.raw_close[-1, s],
            # Prices are adjusted for later dividends; show them on today's quote.
            "range_high": now["window_high"] * panel.raw_close[-1, s] / panel.close[-1, s],
            "range_low": now["window_low"] * panel.raw_close[-1, s] / panel.close[-1, s],
            "range_width_%": now["width"],
            "recent_volume": np.nanmean(recent), "baseline_volume": np.nanmean(earlier),
            "volume_ratio": now["volume_ratio"], "range_ratio": now["range_ratio"],
            "true_range_ratio": now["true_range_ratio"],
            "recent_range_%": np.nanmean(bars.range[-window:, s]),
            "baseline_range_%": np.nanmean(bars.range[-window - baseline:-window, s]),
            "drift": now["drift"], "excess_vs_nifty_%": now["excess_return"],
            **{f"score_{name}": float(value[-1, s]) for name, value in components.items()},
            "score": float(score[-1, s]), "classification": LABELS[label[-1, s]],
        })
    table = pd.DataFrame(rows)
    return table if table.empty else table.sort_values("score", ascending=False, ignore_index=True)
