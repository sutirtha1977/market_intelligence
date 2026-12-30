"""Forward-looking outcomes. The only module that reads bars after the break."""

import numpy as np
import pandas as pd


def add_outcomes(d: pd.DataFrame) -> pd.DataFrame:
    """Market-adjusted return from the next open to the close h sessions after the break."""
    g = d.groupby("symbol", sort=False)
    entry = g["total_open"].shift(-1)
    for h in (5, 10, 20):
        raw = g["total"].shift(-h) / entry - 1
        base = raw.where(d["ok"]).groupby(d["date"]).transform("mean")
        d[f"ret{h}"] = (raw - base) * 100
    ahead = [g["close"].shift(-k) for k in range(1, 11)]
    d["min10"] = np.minimum.reduce(ahead)
    d["max10"] = np.maximum.reduce(ahead)
    return d
