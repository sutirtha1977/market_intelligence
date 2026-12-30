"""Stock-wise history of every SMA and where each stock trades now."""

import numpy as np
import pandas as pd

from research.sma_trend_support.analyse import MIN_TOUCHES, SHRINK, rates
from research.sma_trend_support.measure import RESULTS
from research.sma_trend_support.prices import members

NAMES = {"W": "weekly", "M": "monthly"}
FULL_MIN = {"W": 10, "M": 5}


def main():
    info = members()[["company", "sector"]]
    daily = pd.read_parquet(RESULTS / "daily_clean.parquet", columns=["symbol", "date", "close"])
    last = (
        daily.sort_values("date")
        .groupby("symbol")
        .last()
        .rename(columns={"close": "last_close", "date": "last_date"})
    )
    best_rows, all_rows = [], []
    for freq in ("W", "M"):
        table, _ = rates(freq)
        wide = table.pivot(index=["symbol", "n"], columns="era", values=["touches", "bounces", "extra"])
        flat = pd.DataFrame({f"{a}_{b}": wide[(a, b)] for a, b in wide.columns}).reset_index()
        flat["touches"] = flat["touches_train"] + flat["touches_test"]
        flat["bounces"] = flat["bounces_train"] + flat["bounces_test"]
        flat["extra"] = flat["extra_train"] + flat["extra_test"]
        flat["score"] = flat["extra"] / (flat["touches"] + SHRINK)
        flat["bounce_rate"] = flat["bounces"] / flat["touches"]
        flat["chance_rate"] = (flat["bounces"] - flat["extra"]) / flat["touches"]
        p = flat["chance_rate"].clip(0.02, 0.98)
        flat["z"] = flat["extra"] / np.sqrt(flat["touches"] * p * (1 - p))
        stats = (
            pd.read_parquet(RESULTS / f"trend_stats_{freq}.parquet")
            .groupby(["symbol", "n"])
            .agg(
                trends=("bars", "size"),
                median_length=("bars", "median"),
                worst_drawdown=("worst_drawdown", "median"),
                peak_to_break=("peak_to_break", "median"),
            )
            .reset_index()
        )
        states = pd.read_parquet(RESULTS / f"states_{freq}.parquet")
        flat = flat.merge(stats, how="left", on=["symbol", "n"]).merge(
            states[["symbol", "n", "in_trend", "sma", "atr", "rising"]], how="left", on=["symbol", "n"]
        )
        flat = flat.merge(last, on="symbol").merge(info, on="symbol")
        flat["above_sma"] = flat["last_close"] / flat["sma"] - 1
        flat["atr_above"] = (flat["last_close"] - flat["sma"]) / flat["atr"]
        flat["near_now"] = flat["in_trend"].fillna(False) & flat["atr_above"].between(-0.5, 1)
        early = pd.read_csv(RESULTS / f"choice_{freq}.csv").set_index("symbol")["n"]
        flat["chosen_to_2016"] = flat["symbol"].map(early)
        flat.insert(0, "timeframe", NAMES[freq])
        all_rows.append(flat)
        enough = flat[flat["touches"] >= FULL_MIN[freq]]
        best = enough.loc[enough.groupby("symbol")["score"].idxmax()].sort_values("score", ascending=False)
        good_then = (best["extra_train"] > 0) & (best["touches_train"] >= MIN_TOUCHES[freq])
        good_later = (best["extra_test"] > 0) & (best["touches_test"] >= MIN_TOUCHES[freq])
        best["evidence"] = np.where(
            good_then & good_later, "above chance in both periods", "one period only"
        )
        best_rows.append(best)
        # Did each stock's early choice stay above chance?
        pick = flat[(flat["n"] == flat["chosen_to_2016"]) & (flat["touches_test"] >= 3)]
        print(
            NAMES[freq],
            "stocks with best SMA",
            len(best),
            "| z>3:",
            int((enough["z"] > 3).sum()),
            "z>2:",
            int((enough["z"] > 2).sum()),
            "of",
            len(enough),
            "| early choice above chance later:",
            int((pick["extra_test"] > 0).sum()),
            "of",
            len(pick),
            "| both:",
            int((good_then & good_later).sum()),
        )
        print(
            best.head(12)[
                [
                    "symbol",
                    "n",
                    "touches",
                    "bounces",
                    "bounce_rate",
                    "chance_rate",
                    "z",
                    "extra_train",
                    "extra_test",
                    "evidence",
                ]
            ]
            .round(2)
            .to_string(index=False)
        )
        near = best[best["near_now"]]
        print("near now", len(near))
        print(
            near[
                [
                    "symbol",
                    "sector",
                    "n",
                    "last_close",
                    "sma",
                    "above_sma",
                    "atr_above",
                    "rising",
                    "touches",
                    "bounces",
                    "chance_rate",
                    "evidence",
                ]
            ]
            .round(3)
            .to_string(index=False)
        )
    best = pd.concat(best_rows)
    best.to_csv(RESULTS / "stock_ranking.csv", index=False)
    pd.concat(all_rows).to_csv(RESULTS / "all_stock_sma.csv", index=False)
    print("last dates", last["last_date"].value_counts().to_dict())
    missing = sorted(set(info.index) - set(best["symbol"]))
    print("no usable SMA on either timeframe:", len(missing), missing)
    table, _ = rates("W")
    sector = (
        table.assign(sector=table["symbol"].map(info["sector"]))
        .groupby("sector")
        .agg(
            stocks=("symbol", "nunique"),
            touches=("touches", "sum"),
            bounces=("bounces", "sum"),
            extra=("extra", "sum"),
        )
    )
    sector["rate"], sector["excess"] = (
        sector["bounces"] / sector["touches"],
        sector["extra"] / sector["touches"],
    )
    sector.to_csv(RESULTS / "sectors_W.csv")
    print(sector.round(3).to_string())


if __name__ == "__main__":
    main()
