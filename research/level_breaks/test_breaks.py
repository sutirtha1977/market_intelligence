"""Checks on simulated prices: no look-ahead, no false edge, and a planted edge is found."""

import numpy as np
import pandas as pd

from research.level_breaks.analyse import shares, side_frame
from research.level_breaks.breaks import LEVELS, add_features, find_breaks


def market(seed: int, stocks: int = 60, days: int = 1500) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    frames = []
    dates = pd.bdate_range("2017-01-02", periods=days)
    common = rng.normal(0, 0.006, days)
    for k in range(stocks):
        night = rng.normal(0, 0.007, days) + common * 0.4
        day = rng.normal(0, 0.014, (days, 10)) / np.sqrt(10) + common[:, None] * 0.06
        steps = np.column_stack([night, day]).ravel().cumsum().reshape(days, 11)
        path = 100 * np.exp(steps)
        frame = pd.DataFrame({"date": dates, "symbol": f"S{k:02d}", "open": path[:, 0]})
        frame["high"], frame["low"], frame["close"] = path.max(1), path.min(1), path[:, -1]
        size = np.abs(steps[:, -1] - np.r_[0, steps[:-1, -1]])
        frame["volume"] = 1e6 * np.exp(rng.normal(0, 0.4, days) + 15 * size)
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def result(d: pd.DataFrame) -> pd.DataFrame:
    d["ok"] = d["bar"] >= 120
    rows = [r for s in ("up", "down") for v in LEVELS for r in shares(side_frame(d, s), s, v)]
    r = pd.DataFrame(rows)
    return r[(r["era"] == "2017-26") & r["kind"].isin(["is_gap", "is_super"])]


def test_later_bars_do_not_change_breaks():
    raw = market(1, 8, 900)
    cut = raw["date"].unique()[600]
    full = find_breaks(add_features(raw))
    part = find_breaks(add_features(raw[raw["date"] <= cut]))
    columns = [c for c in full if c.endswith(("_up", "_down"))]
    full = full[full["date"] <= cut].reset_index(drop=True)
    pd.testing.assert_frame_equal(full[columns], part[columns])
    assert part[[f"{v}_up" for v in LEVELS]].notna().sum().min() > 10


def test_no_edge_is_rarely_reported():
    wrong = 0
    for seed in range(5):
        r = result(find_breaks(add_features(market(seed + 10))))
        wrong += int(((r["lo"] > 0) | (r["hi"] < 0)).sum())
    assert wrong <= 3  # of 60


def test_planted_heavy_volume_is_found():
    d = find_breaks(add_features(market(3)))
    hit = d["sma20_up"].notna() & (np.arange(len(d)) % 4 == 0)
    d.loc[hit, "super_up"] = True
    r = result(d)
    row = r[(r["level"] == "sma20") & (r["side"] == "up") & (r["kind"] == "is_super")].iloc[0]
    assert row["lo"] > 0
