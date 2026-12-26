"""Run from the project root:  .venv/bin/python -m research.delivery_momentum

Reads the database read-only and writes only to ./results.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import analysis as a
from .data import load, market_sessions, prepare
from .forward import HORIZONS, add_excess, measure

RESULTS = Path(__file__).resolve().parent / "results"
IST = timezone(timedelta(hours=5, minutes=30))


def table(frame: pd.DataFrame) -> str:
    def show(value):
        if isinstance(value, (float, np.floating)):
            return "n/a" if np.isnan(value) else f"{value:,.2f}"
        return f"{value:,}" if isinstance(value, (int, np.integer)) else str(value)

    lines = ["| " + " | ".join(map(str, frame.columns)) + " |", "|" + " --- |" * len(frame.columns)]
    lines += ["| " + " | ".join(show(v) for v in row) + " |" for row in frame.itertuples(index=False)]
    return "\n".join(lines)


def grouped_stats(days: pd.DataFrame, groups: list[tuple[str, pd.Series]]) -> pd.DataFrame:
    parts = [a.stats(days[mask]).assign(range=name) for name, mask in groups]
    out = pd.concat(parts, ignore_index=True)
    return out[["range", *[c for c in out.columns if c != "range"]]]


def by_year(days: pd.DataFrame, groups) -> pd.DataFrame:
    rows = []
    for name, mask in groups:
        for year, part in days[mask].groupby(days.loc[mask, "date"].dt.year):
            row = {"range": name, "year": str(year), "observations": len(part),
                   "symbols": part["symbol_id"].nunique()}
            for n in HORIZONS:
                row[f"up_pct_{n}d"] = 100 * part[f"up_{n}"].mean()
                row[f"avg_ret_{n}d"] = part[f"ret_{n}"].mean()
                row[f"edge_ret_{n}d"] = part[f"x_ret_{n}"].mean()
            rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    now = datetime.now(IST)
    print("Reading the database (read-only)...")
    prices, symbols = load()
    # Before 19:00 IST today's bar may be unfinished.
    last = now.date() if now.hour >= 19 else now.date() - timedelta(days=1)
    prices = prices[prices["date"] <= pd.Timestamp(last)]
    if prices.empty:
        raise SystemExit("No daily India equity prices from 2021.")

    sessions = market_sessions(prices)
    bars = prepare(prices, sessions)
    print(f"{len(bars):,} traded bars; measuring qualifying days...")
    days = measure(bars, sessions)
    if days.empty:
        raise SystemExit("No qualifying days. Check that the NSE bhavcopy data is loaded.")
    days = add_excess(days)

    bins = [(a.label(low, low + 10), a.in_range(days, low, low + 10)) for low in range(0, 100, 10)]
    thresholds = [(a.label(low, 100), a.in_range(days, low, 100)) for low in range(20, 91, 10)]
    everything = [("all qualifying days", days["deliv_per"] > 0)]

    train, test = a.split(days)
    ranked = a.rank_ranges(train, test)
    if ranked.empty:
        raise SystemExit("Too little data to rank delivery ranges.")
    best = ranked.iloc[0]
    best_mask = a.in_range(days, best["low"], best["high"])
    conclusion = a.judge(best, test)

    bin_stats = grouped_stats(days, everything + bins)
    ten = []
    for name, mask in bins:
        low_ci, high_ci = a.interval(days[mask], "x_ret_10")
        ten.append({"range": name, "edge_ret_10d": days.loc[mask, "x_ret_10"].mean(),
                    "low_95": low_ci, "high_95": high_ci})
    ten = pd.DataFrame(ten)

    checks = [
        ("as measured", best_mask),
        ("average turnover at least Rs 1 crore", best_mask & (days["avg_turnover"] >= 100)),
        ("without entries locked at one price", best_mask & ~days["locked_entry"]),
        ("without suspected splits", best_mask & ~days["split_suspect"]),
    ]
    sensitivity = grouped_stats(days, checks).rename(columns={"range": "check"})
    from_close = a.stats(days[best_mask], "close_")

    last_bar = bars.groupby("symbol_id")["date"].max()
    first_bar = bars.groupby("symbol_id")["date"].min()
    coverage = pd.DataFrame([
        ("Signal dates", f"{days['date'].min():%d %b %Y} to {days['date'].max():%d %b %Y}"),
        ("Symbols with traded bars", f"{bars['symbol_id'].nunique():,}"),
        ("Symbols with qualifying days", f"{days['symbol_id'].nunique():,}"),
        ("Qualifying observations", f"{len(days):,}"),
        ("High-volume days above Rs 100 without a delivery %",
         f"{int((bars['high_volume'] & ~bars['qualifying']).sum()):,}"),
        ("Symbols that stopped trading over 30 days before the end",
         f"{int((last_bar < bars['date'].max() - pd.Timedelta(days=30)).sum()):,}"),
        ("Symbols first seen after January 2021",
         f"{int((first_bar > pd.Timestamp('2021-01-31')).sum()):,}"),
        ("Observations with a suspected split in the average", f"{int(days['split_suspect'].sum()):,}"),
        ("Observations with next open locked", f"{int(days['locked_entry'].sum()):,}"),
    ], columns=["item", "value"])

    year_groups = everything + bins + [(f"best: {best['range']}", best_mask)]
    yearly = by_year(days, year_groups)
    thresholds_stats = grouped_stats(days, thresholds)

    RESULTS.mkdir(exist_ok=True)
    for name, frame in (
        ("ranked_ranges", ranked), ("bins", bin_stats), ("thresholds", thresholds_stats),
        ("by_year", yearly), ("sensitivity", sensitivity), ("from_signal_close", from_close),
        ("coverage", coverage), ("bins_10d_interval", ten),
    ):
        frame.to_csv(RESULTS / f"{name}.csv", index=False)
    keep = ["symbol", "date", "close", "ttl_trd_qnty", "avg_qnty", "deliv_per", "entry_open"]
    keep += [f"{k}_{n}" for n in HORIZONS for k in ("ret", "mfe", "mae")]
    days.merge(symbols, on="symbol_id")[keep].to_csv(
        RESULTS / "observations.csv.gz", index=False, date_format="%Y-%m-%d"
    )

    leaders = [
        (row["range"], a.in_range(test, row["low"], row["high"]))
        for _, row in ranked.head(5).iterrows()
    ]
    leader_stats = grouped_stats(test, leaders)
    leader_stats.to_csv(RESULTS / "top_ranges_test_period.csv", index=False)

    top = ranked.head(15)[["range", "consistency_pct", "strength", "train_obs", "test_obs",
                           "test_symbols", "test_consistency_horizons", "test_strength",
                           "test_up_pct_10d", "test_avg_ret_10d"]].copy()
    top.insert(0, "rank", range(1, len(top) + 1))
    year_view = yearly[yearly["range"].isin([f"best: {best['range']}", "all qualifying days"])]
    year_view = year_view[["range", "year", "observations", "symbols", "up_pct_10d",
                           "avg_ret_10d", "edge_ret_5d", "edge_ret_10d", "edge_ret_20d"]]
    report = f"""# Delivery % after above-average volume, from 2021

Run {now:%d %b %Y %H:%M} IST. Method and definitions: `../METHODOLOGY.md`.

## Conclusion

**{conclusion}**

Entry is the next session's open. "edge" is the difference from all qualifying days on the
same date. Returns are percentages before the assumed {a.COST_PCT}% cost.

## Ranked delivery ranges

Ranked on 2021-2023 only. The `test_` columns are 2024 onwards and were not used to rank.
`consistency_pct` is the share of year and horizon cells that beat the average.

{table(top)}

## Top five ranges in detail, 2024 onwards only

{table(leader_stats)}

## Delivery ranges, all years

{table(bin_stats)}

### 10-day edge with 95% range

{table(ten)}

## Thresholds, all years

{table(thresholds_stats)}

## Year by year

All ranges are in `by_year.csv`.

{table(year_view)}

## Best range: robustness

{table(sensitivity[["check", "days", "observations", "up_pct", "avg_ret", "edge_ret"]])}

Measured from the signal day's close instead (not normally tradeable):

{table(from_close)}

## Coverage and limits

{table(coverage)}

Only companies in the current symbol list are covered, so most delisted companies are missing
and results are likely too favourable. Liquidity, price impact and taxes are not modelled.
Overlapping holding periods make observations far less independent than their count suggests.
This describes past data and is not a buy or sell recommendation.
"""
    (RESULTS / "REPORT.md").write_text(report, encoding="utf-8")
    print()
    print(top.head(5).round(2).to_string(index=False))
    print(f"\n{conclusion}\nSaved to {RESULTS}")


if __name__ == "__main__":
    np.seterr(invalid="ignore")
    main()
