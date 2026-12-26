"""Summaries, breakdowns, uncertainty and the written report."""

import numpy as np
import pandas as pd

from .outcomes import HORIZONS

RESAMPLES = 5000
SEED = 20261225
# 95% confidence across the four horizons together (Bonferroni).
TAILS = (100 * 0.05 / 8, 100 - 100 * 0.05 / 8)
COST_PCT = 0.25  # assumed round-trip cost, % of position


def month_interval(excess: pd.Series, dates: pd.Series) -> tuple[float, float]:
    """Interval for the mean of `excess`, resampling whole calendar months."""
    grouped = excess.groupby(dates.dt.to_period("M")).agg(["sum", "size"])
    if len(grouped) < 12:
        return (np.nan, np.nan)
    pick = np.random.default_rng(SEED).integers(0, len(grouped), (RESAMPLES, len(grouped)))
    means = grouped["sum"].to_numpy()[pick].sum(1) / grouped["size"].to_numpy()[pick].sum(1)
    low, high = np.percentile(means, TAILS)
    return (float(low), float(high))


def horizon_summary(all_days: pd.DataFrame, chosen: pd.DataFrame) -> pd.DataFrame:
    """Hit rates for `chosen` rows against all eligible stocks on the same dates."""
    rows = []
    for n in HORIZONS:
        ok = chosen[chosen[f"status_{n}"] == "ok"]
        base = all_days[all_days[f"status_{n}"] == "ok"].groupby("date")[[f"up_{n}", f"ret_{n}"]].mean()
        same = base.reindex(ok["date"])
        up_excess = pd.Series(ok[f"up_{n}"].to_numpy() - same[f"up_{n}"].to_numpy(), index=ok.index)
        ret_excess = pd.Series(ok[f"ret_{n}"].to_numpy() - same[f"ret_{n}"].to_numpy(), index=ok.index)
        up_low, up_high = month_interval(up_excess, ok["date"])
        ret_low, ret_high = month_interval(ret_excess, ok["date"])
        rows.append({
            "horizon": f"T+{n}",
            "signals": len(chosen),
            "measured": len(ok),
            "excluded_not_yet": int((chosen[f"status_{n}"] == "not_yet").sum()),
            "excluded_no_bar": int((chosen[f"status_{n}"] == "no_bar").sum()),
            "higher": int(ok[f"up_{n}"].sum()),
            "higher_pct": 100 * ok[f"up_{n}"].mean(),
            "unchanged": int(ok[f"flat_{n}"].sum()),
            "same_date_all_stocks_pct": 100 * same[f"up_{n}"].mean(),
            "edge_points": 100 * up_excess.mean(),
            "edge_low": 100 * up_low,
            "edge_high": 100 * up_high,
            "avg_return_pct": ok[f"ret_{n}"].mean(),
            "median_return_pct": ok[f"ret_{n}"].median(),
            "excess_return_pct": ret_excess.mean(),
            "excess_return_low": ret_low,
            "excess_return_high": ret_high,
        })
    return pd.DataFrame(rows)


def breakdown(signals: pd.DataFrame, key: str) -> pd.DataFrame:
    """Per group: signals, then measured / higher / % for each horizon and pooled."""
    grouped = signals.groupby(key, sort=True)
    table = grouped.size().rename("signals").to_frame()
    total_measured = total_higher = 0
    for n in HORIZONS:
        measured = grouped[f"up_{n}"].count()
        higher = grouped[f"up_{n}"].sum().astype(int)
        table[f"t{n}_measured"] = measured
        table[f"t{n}_higher"] = higher
        table[f"t{n}_higher_pct"] = 100 * higher / measured.replace(0, np.nan)
        table[f"t{n}_avg_return_pct"] = grouped[f"ret_{n}"].mean()
        total_measured += measured
        total_higher += higher
    table["overall_measured"] = total_measured
    table["overall_higher"] = total_higher
    table["overall_higher_pct"] = 100 * total_higher / total_measured.replace(0, np.nan)
    return table.reset_index()


def overall_summary(signals: pd.DataFrame) -> pd.DataFrame:
    """Pooled observations, and the signals that have all four horizons."""
    measured = int(sum(signals[f"up_{n}"].count() for n in HORIZONS))
    higher = int(sum(signals[f"up_{n}"].sum() for n in HORIZONS))
    ups = signals[[f"up_{n}" for n in HORIZONS]]
    complete = ups[ups.notna().all(axis=1)]
    count = complete.sum(axis=1)
    rows = [("All signal-horizon observations pooled", measured, higher),
            ("Signals with all 4 horizons: higher on all 4", len(complete), int((count == 4).sum())),
            ("Signals with all 4 horizons: higher on at least 1", len(complete), int((count >= 1).sum())),
            ("Signals with all 4 horizons: higher on none", len(complete), int((count == 0).sum()))]
    table = pd.DataFrame(rows, columns=["measure", "out_of", "count"])
    table["pct"] = 100 * table["count"] / table["out_of"].replace(0, np.nan)
    return table


def markdown(table: pd.DataFrame) -> str:
    def show(value):
        if isinstance(value, float):
            return "n/a" if np.isnan(value) else f"{value:,.2f}"
        return f"{value:,}" if isinstance(value, (int, np.integer)) else str(value)

    lines = ["| " + " | ".join(table.columns) + " |", "|" + " --- |" * len(table.columns)]
    for row in table.itertuples(index=False):
        lines.append("| " + " | ".join(show(v) for v in row) + " |")
    return "\n".join(lines)


def verdict(summary: pd.DataFrame) -> str:
    """Apply the pass rule written in METHODOLOGY.md."""
    passed = summary[(summary["edge_low"] > 0) & (summary["excess_return_pct"] > COST_PCT)]
    if len(passed):
        return ("PASS on " + ", ".join(passed["horizon"]) + ": higher-close rate beats the "
                "same-date average beyond chance, and the extra return exceeds assumed costs.")
    beats = summary[summary["edge_low"] > 0]
    if len(beats):
        return ("FAIL: the higher-close rate beats the same-date average on "
                + ", ".join(beats["horizon"]) + ", but the extra return does not cover assumed costs.")
    if summary["edge_low"].isna().all():
        return "NOT ENOUGH DATA: fewer than 12 months with signals."
    return "FAIL: no horizon beats the same-date average stock beyond what chance explains."
