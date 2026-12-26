"""Delivery % ranges: statistics, selection on 2021-2023, check on 2024 onwards."""

import numpy as np
import pandas as pd

from .forward import HORIZONS

GRID = 5  # range edges, in delivery % points
TEST_START = pd.Timestamp("2024-01-01")
MIN_OBS = 2000
MIN_SYMBOLS = 200
COST_PCT = 0.25
RESAMPLES = 4000


def in_range(days: pd.DataFrame, low: int, high: int) -> pd.Series:
    return (days["deliv_per"] > low) & (days["deliv_per"] <= high)


def label(low: int, high: int) -> str:
    if high == 100:
        return f"above {low}%"
    return f"{low}-{high}%" if low else f"up to {high}%"


def split(days: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Training days end 20 sessions early so their outcomes stay out of the test period."""
    before = days[days["date"] < TEST_START]
    cut = before["session"].max() - max(HORIZONS)
    return before[before["session"] <= cut], days[days["date"] >= TEST_START]


def stats(part: pd.DataFrame, prefix: str = "") -> pd.DataFrame:
    rows = []
    for n in HORIZONS:
        ok = part[part[f"{prefix}ret_{n}"].notna()]
        row = {
            "days": n,
            "observations": len(ok),
            "symbols": ok["symbol_id"].nunique(),
            "up_pct": 100 * ok[f"{prefix}up_{n}"].mean(),
            "avg_ret": ok[f"{prefix}ret_{n}"].mean(),
            "median_ret": ok[f"{prefix}ret_{n}"].median(),
            "edge_up_points": 100 * ok[f"x_{prefix}up_{n}"].mean(),
            "edge_ret": ok[f"x_{prefix}ret_{n}"].mean(),
        }
        if not prefix:
            row |= {
                "avg_max_gain": ok[f"mfe_{n}"].mean(),
                "median_max_gain": ok[f"mfe_{n}"].median(),
                "avg_max_fall": ok[f"mae_{n}"].mean(),
                "median_max_fall": ok[f"mae_{n}"].median(),
            }
        rows.append(row)
    return pd.DataFrame(rows)


def interval(part: pd.DataFrame, column: str) -> tuple[float, float]:
    """95% interval of the mean, resampling whole months (nearby days are not independent)."""
    values = part[column].dropna()
    grouped = values.groupby(part.loc[values.index, "date"].dt.to_period("M")).agg(["sum", "size"])
    if len(grouped) < 12:
        return (np.nan, np.nan)
    pick = np.random.default_rng(1).integers(0, len(grouped), (RESAMPLES, len(grouped)))
    means = grouped["sum"].to_numpy()[pick].sum(1) / grouped["size"].to_numpy()[pick].sum(1)
    return tuple(np.percentile(means, [2.5, 97.5]))


def rank_ranges(train: pd.DataFrame, test: pd.DataFrame) -> pd.DataFrame:
    """Every range on the grid with enough data, ranked on the training years only.

    consistency: share of (year, horizon) cells that beat the same-date average.
    strength: that extra return averaged over the horizons.
    """
    columns = [f"x_ret_{n}" for n in HORIZONS]
    years = train["date"].dt.year
    rows = []
    for low in range(0, 100, GRID):
        for high in range(low + GRID, 101, GRID):
            if (low, high) == (0, 100):
                continue
            mask = in_range(train, low, high)
            chosen = train[mask]
            if len(chosen) < MIN_OBS or chosen["symbol_id"].nunique() < MIN_SYMBOLS:
                continue
            yearly = chosen[columns].groupby(years[mask]).mean()
            later = test[in_range(test, low, high)]
            row = {
                "range": label(low, high), "low": low, "high": high,
                "consistency_pct": 100 * (yearly > 0).to_numpy().mean(),
                "strength": chosen[columns].mean().mean(),
                "train_obs": len(chosen),
                "test_obs": len(later),
                "test_symbols": later["symbol_id"].nunique(),
                "test_consistency_horizons": int((later[columns].mean() > 0).sum()),
                "test_strength": later[columns].mean().mean(),
            }
            for n in HORIZONS:
                row[f"test_up_pct_{n}d"] = 100 * later[f"up_{n}"].mean()
                row[f"test_avg_ret_{n}d"] = later[f"ret_{n}"].mean()
            rows.append(row)
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values(
        ["consistency_pct", "strength"], ascending=False
    ).reset_index(drop=True)


def judge(best: pd.Series, test: pd.DataFrame) -> str:
    """The pass rule in METHODOLOGY.md, applied to the training winner on the test years."""
    chosen = test[in_range(test, best["low"], best["high"])]
    result = stats(chosen)
    low, _ = interval(chosen, "x_ret_10")
    beats = (result["edge_ret"] > 0).sum() >= 4 and low > 0
    pays = result.set_index("days").loc[10, "avg_ret"] > COST_PCT
    name = best["range"]
    if beats and pays:
        return f"CONFIRMED: delivery {name} held up in 2024 onwards and covered costs at 10 days."
    if beats:
        return (f"RELATIVE ONLY: delivery {name} beat other high-volume days in 2024 onwards, "
                "but did not make money after costs at 10 days.")
    return (f"NOT CONFIRMED: delivery {name} was best in 2021-2023 but did not clearly beat "
            "other high-volume days afterwards. No threshold is supported.")
