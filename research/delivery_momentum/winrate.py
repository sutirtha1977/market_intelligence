"""Is there a rule with at least 70% winners and a worthwhile average profit?

Run from the project root:  .venv/bin/python -m research.delivery_momentum.winrate

Pass mark, fixed before any result was seen:
  2021-2023: win rate >= 70%, average after cost >= 0.5%, at least 500 trades,
  and a profit in both 2022 and 2023. The passing rule whose weakest year is
  best is chosen.
  2024 onwards: that one rule must again reach 70% and 0.5%, with the 95% range
  of its average (monthly resampling) above zero.
The 2024 onwards data was already looked at for delivery ranges, so it is not a
fully untouched test.
"""

from datetime import datetime, timedelta
from itertools import product

import numpy as np
import pandas as pd

from . import analysis as a
from .__main__ import IST, RESULTS, table
from .data import add_conditions, load, market_sessions, prepare
from .forward import simulate

WIN_GOAL, NET_GOAL, MIN_TRADES = 70.0, 0.5, 500
EXITS = list(product((2, 3, 5, 8), (None, 5, 8), (10, 20)))


def filters(days: pd.DataFrame) -> dict[str, np.ndarray]:
    delivery = {
        "any delivery": days["deliv_per"] > 0,
        "delivery above 50%": days["deliv_per"] > 50,
        "delivery 60-90%": (days["deliv_per"] > 60) & (days["deliv_per"] <= 90),
    }
    stock = {"any stock trend": True, "stock above 50 and 200 day average": days["stock_up"]}
    market = {"any market": True, "market rising": days["market_up"]}
    return {
        ", ".join((d, s, m)): np.asarray(delivery[d] & stock[s] & market[m])
        for d, s, m in product(delivery, stock, market)
    }


def summary(result: np.ndarray, mask: np.ndarray) -> dict:
    net = result[mask & ~np.isnan(result)] - a.COST_PCT
    if not len(net):
        return {"trades": 0, "win_pct": np.nan, "avg_net": np.nan, "avg_loss": np.nan}
    return {"trades": len(net), "win_pct": 100 * (net > 0).mean(), "avg_net": net.mean(),
            "avg_loss": net[net <= 0].mean() if (net <= 0).any() else 0.0}


def main() -> None:
    now = datetime.now(IST)
    print("Reading the database (read-only)...")
    prices, _ = load()
    last = now.date() if now.hour >= 19 else now.date() - timedelta(days=1)
    prices = prices[prices["date"] <= pd.Timestamp(last)]
    sessions = market_sessions(prices)
    bars = add_conditions(prepare(prices, sessions))
    # Every rule uses the same days, those with 200 bars of history.
    keep = (bars["qualifying"] & bars["has_history"]).to_numpy()
    if not keep.any():
        raise SystemExit("No qualifying days with 200 days of history.")
    days = bars[keep]
    print(f"{len(days):,} qualifying days; testing {len(EXITS)} exits...")

    before = (days["date"] < a.TEST_START).to_numpy()
    if not before.any():
        raise SystemExit("No data before 2024.")
    # Stop 20 sessions early so no training trade reaches the test period.
    train = before & (days["session"] <= days["session"][before].max() - 20).to_numpy()
    test = ~before
    year = days["date"].dt.year.to_numpy()
    selections = filters(days)

    rows, results = [], {}
    for exit_rule, result in simulate(bars, sessions, keep, EXITS):
        results[exit_rule] = result.astype(np.float32)
        target, stop, hold = exit_rule
        for name, mask in selections.items():
            inside, later = summary(result, mask & train), summary(result, mask & test)
            yearly = [summary(result, mask & train & (year == y))["avg_net"] for y in (2022, 2023)]
            rows.append({
                "filter": name, "target": target, "stop": stop or "none", "days": hold,
                **{f"train_{k}": v for k, v in inside.items()},
                "worst_year_net": np.nan if np.isnan(yearly).any() else min(yearly),
                **{f"test_{k}": v for k, v in later.items()},
            })
    rules = pd.DataFrame(rows)
    passed = rules[
        (rules["train_win_pct"] >= WIN_GOAL) & (rules["train_avg_net"] >= NET_GOAL)
        & (rules["train_trades"] >= MIN_TRADES) & (rules["worst_year_net"] > 0)
    ].sort_values("worst_year_net", ascending=False)
    held = passed[(passed["test_win_pct"] >= WIN_GOAL) & (passed["test_avg_net"] >= NET_GOAL)]

    yearly_rows = []
    if passed.empty:
        conclusion = "NO RULE reached both goals in 2021-2023."
    else:
        best = passed.iloc[0]
        stop = None if best["stop"] == "none" else int(best["stop"])
        result = results[(int(best["target"]), stop, int(best["days"]))].astype(float)
        mask = selections[best["filter"]]
        later = pd.DataFrame({"date": days["date"], "net": result - a.COST_PCT})[mask & test]
        low, high = a.interval(later, "net")
        ok = best["test_win_pct"] >= WIN_GOAL and best["test_avg_net"] >= NET_GOAL and low > 0
        conclusion = (
            f"{'PASS' if ok else 'FAIL'}: {best['filter']}; target {best['target']}%, stop "
            f"{best['stop']}, up to {best['days']} days. 2024 onwards: {best['test_win_pct']:.1f}% "
            f"winners, average {best['test_avg_net']:+.2f}% (95% range {low:+.2f} to {high:+.2f})."
        )
        yearly_rows = [{"year": str(y), **summary(result, mask & (year == y))}
                       for y in np.unique(year)]

    RESULTS.mkdir(exist_ok=True)
    rules.to_csv(RESULTS / "winrate_all_rules.csv", index=False)
    shown = ["filter", "target", "stop", "days", "train_win_pct", "train_avg_net",
             "test_trades", "test_win_pct", "test_avg_net", "test_avg_loss"]
    closest = rules[rules["train_win_pct"] >= WIN_GOAL].nlargest(10, "train_avg_net")
    empty = "None."
    report = f"""# Win-rate test

Run {now:%d %b %Y %H:%M} IST. Pass mark and method: see `../winrate.py`.

## Conclusion

**{conclusion}**

{len(rules):,} rules tried. {len(passed)} passed on 2021-2023; {len(held)} of those also reached
both goals afterwards. Returns are % after {a.COST_PCT}% cost.

## Rules that passed on 2021-2023 (best first)

{table(passed[shown].head(15)) if len(passed) else empty}

## Highest 2021-2023 average among rules with at least 70% winners

{table(closest[shown]) if len(closest) else empty}

## Chosen rule by year

{table(pd.DataFrame(yearly_rows)) if yearly_rows else empty}

Missing delisted companies make results look better than they were. Price impact and taxes
are not modelled, and a target is assumed filled whenever the day's high reaches it.
This describes past data and is not a buy or sell recommendation.
"""
    (RESULTS / "WINRATE.md").write_text(report, encoding="utf-8")
    print(f"\n{conclusion}\n{len(passed)} rules passed 2021-2023, {len(held)} held afterwards."
          f"\nSaved to {RESULTS / 'WINRATE.md'}")


if __name__ == "__main__":
    np.seterr(invalid="ignore")
    main()
