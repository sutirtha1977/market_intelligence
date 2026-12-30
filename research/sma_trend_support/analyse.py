"""Choose SMAs on data to 2016, then test the choices on 2017 onwards."""

import json

import numpy as np
import pandas as pd

from research.sma_trend_support.engine import PERIODS, detect, shuffle_bars
from research.sma_trend_support.measure import BLOCK, RESULTS, SPLIT, WALK_YEARS, Panel
from research.sma_trend_support.prices import members

SHRINK = 10
MIN_TOUCHES = {"W": 5, "M": 3}
RNG = np.random.default_rng(7)


def rates(freq):
    """Touches, bounces and chance rate for each stock, SMA and era."""
    touches = pd.read_parquet(RESULTS / f"touches_{freq}.parquet").query("shift == 0")
    touches = touches[touches["touch_date"].notna()]
    touches["era"] = np.where(touches["touch_date"] > SPLIT, "test", "train")
    usable = touches[(touches["era"] == "test") | (touches["done_date"] <= SPLIT)]
    real = (
        usable.groupby(["symbol", "n", "era"])["bounced"].agg(touches="size", bounces="sum").reset_index()
    )
    chance = pd.read_parquet(RESULTS / f"chance_{freq}.parquet")
    pooled = chance.groupby(["n", "era"])[["touches", "bounces"]].sum()
    pooled = (pooled["bounces"] / pooled["touches"]).rename("pooled")
    chance["chance"] = (chance["bounces"] / chance["touches"]).where(chance["touches"] >= 100)
    chance = chance.join(pooled, on=["n", "era"])
    chance["chance"] = chance["chance"].fillna(chance["pooled"])
    table = chance[["symbol", "n", "era", "chance"]].merge(real, how="left", on=["symbol", "n", "era"])
    table[["touches", "bounces"]] = table[["touches", "bounces"]].fillna(0)
    table["extra"] = table["bounces"] - table["chance"] * table["touches"]
    table["score"] = table["extra"] / (table["touches"] + SHRINK)
    return table, usable.merge(chance[["symbol", "n", "era", "chance"]], on=["symbol", "n", "era"])


def choose(table, freq):
    """Best SMA per stock, plus the single common SMA."""
    eligible = table[table["touches"] >= MIN_TOUCHES[freq]]
    own = eligible.loc[eligible.groupby("symbol")["score"].idxmax()].set_index("symbol")["n"]
    pooled = table.groupby("n")[["extra", "touches"]].sum()
    return own, int((pooled["extra"] / pooled["touches"]).idxmax())


def quarter_sums(events):
    quarter = events["touch_date"].dt.to_period("Q")
    extra = events["bounced"] - events["chance"]
    return pd.DataFrame(
        {
            "extra": extra.groupby(quarter).sum(),
            "touches": extra.groupby(quarter).size(),
            "bounces": events["bounced"].groupby(quarter).sum(),
        }
    )


def compare(groups, level=0.975, draws=4000):
    """Excess of each group and its gap to the first, resampling calendar quarters."""
    sums = {k: quarter_sums(v) for k, v in groups.items()}
    index = sorted(set().union(*(s.index for s in sums.values())))
    sums = {k: s.reindex(index).fillna(0) for k, s in sums.items()}
    pick = RNG.integers(len(index), size=(draws, len(index)))
    tail = (1 - level) / 2 * 100
    out, base = [], None
    for name, s in sums.items():
        extra, count = s["extra"].to_numpy(), s["touches"].to_numpy()
        sample = extra[pick].sum(1) / count[pick].sum(1)
        point = extra.sum() / count.sum()
        base = (point, sample) if base is None else base
        gap = base[1] - sample
        out.append(
            {
                "group": name,
                "touches": int(count.sum()),
                "bounce_rate": s["bounces"].sum() / count.sum(),
                "excess": point,
                "low": np.percentile(sample, tail),
                "high": np.percentile(sample, 100 - tail),
                "own_minus_this": base[0] - point,
                "gap_low": np.percentile(gap, tail),
                "gap_high": np.percentile(gap, 100 - tail),
            }
        )
    return pd.DataFrame(out)


def take(events, own):
    """Events on each stock's chosen SMA. `own` maps symbol to n."""
    return events[events["n"] == events["symbol"].map(own)]


def persistence(table):
    """Within-stock rank correlation of SMA scores between the two eras."""
    wide = table.pivot_table(index=["symbol", "n"], columns="era", values=["score", "touches"])
    ok = (wide["touches"] >= 3).all(axis=1)
    score = wide["score"][ok]
    # Remove the pattern common to all stocks, so only stock-specific skill remains.
    score = score - score.groupby("n").transform("mean")
    size = score.groupby("symbol")["train"].transform("size")
    score = score[size >= 4]

    def average(frame):
        ranks = frame.groupby("symbol").rank()
        ranks = ranks - ranks.groupby("symbol").transform("mean")
        top = (ranks["train"] * ranks["test"]).groupby("symbol").sum()
        base = np.sqrt((ranks**2).groupby("symbol").sum().prod(axis=1))
        return (top / base).mean()

    actual = average(score)
    draws = []
    # Pair each stock's early scores with another stock's later scores.
    early, late = score["train"].unstack("n"), score["test"].unstack("n")
    for _ in range(300):
        mixed = late.iloc[RNG.permutation(len(late))].set_axis(late.index)
        frame = pd.DataFrame({"train": early.stack(), "test": mixed.stack()}).dropna()
        frame = frame[frame.groupby("symbol")["train"].transform("size") >= 4]
        draws.append(average(frame))
    return {
        "stocks": int(score.index.get_level_values(0).nunique()),
        "rank_correlation": actual,
        "chance_low": np.percentile(draws, 2.5),
        "chance_high": np.percentile(draws, 97.5),
    }


def sector_spread(events, sectors):
    """Do sectors differ in excess by more than noise? Shuffle sector labels across stocks."""
    rows = []
    for n, part in events.groupby("n"):
        per = (
            part.assign(extra=part["bounced"] - part["chance"])
            .groupby("symbol")
            .agg(extra=("extra", "sum"), touches=("extra", "size"))
        )
        mean = per["extra"].sum() / per["touches"].sum()

        def between(labels, per=per, mean=mean):
            g = per.groupby(np.asarray(labels)).sum()
            return (g["touches"] * (g["extra"] / g["touches"] - mean) ** 2).sum()

        labels = sectors.reindex(per.index).to_numpy()
        actual = between(labels)
        draws = np.array([between(RNG.permutation(labels)) for _ in range(500)])
        rows.append(
            {"n": n, "statistic": actual, "chance_mean": draws.mean(), "p": (draws >= actual).mean()}
        )
    return pd.DataFrame(rows)


def stock_spread(freq, copies=100):
    """Do stocks differ in bounce rate by more than in shuffled prices, where they cannot?"""
    panel = Panel(pd.read_parquet(RESULTS / f"bars_{freq}.parquet"))
    cols = len(panel.symbols)
    era = (panel.date > np.datetime64(SPLIT)).astype(int)
    shuffled = shuffle_bars(*panel.ohlc, era, BLOCK[freq], copies, np.random.default_rng(99))
    rows = []
    for n in PERIODS:

        def counts(events, width):
            return (
                np.bincount(events[1], minlength=width),
                np.bincount(events[1], weights=events[3], minlength=width),
            )

        size, wins = (x.reshape(copies, cols) for x in counts(detect(*shuffled, n), cols * copies))
        real_size, real_wins = counts(detect(*panel.ohlc, n), cols)
        p = (wins.sum(0) / np.maximum(size.sum(0), 1)).clip(0.02, 0.98)

        def unevenness(size, wins, p=p):
            """Spread of excess across stocks, after removing the average excess."""
            use = size >= 5
            mean = (wins - p * size)[use].sum() / size[use].sum()
            return ((wins - (p + mean) * size)[use] ** 2 / (size * p * (1 - p))[use]).mean()

        draws = np.array([unevenness(size[k], wins[k]) for k in range(copies)])
        actual = unevenness(real_size, real_wins)
        rows.append(
            {
                "n": n,
                "statistic": actual,
                "chance_mean": draws.mean(),
                "p": (draws >= actual).mean(),
                "stocks": int((real_size >= 5).sum()),
            }
        )
    return pd.DataFrame(rows)


def placebo(freq):
    """Excess at each shift of the line, by era."""
    real = pd.read_parquet(RESULTS / f"touches_{freq}.parquet")
    real["era"] = np.where(real["touch_date"] > SPLIT, "test", "train")
    real = real.groupby(["n", "shift", "era"])["bounced"].agg(["size", "mean"])
    null = (
        pd.read_parquet(RESULTS / f"placebo_{freq}.parquet")
        .groupby(["n", "shift", "era"])[["touches", "bounces"]]
        .sum()
    )
    real["chance"] = null["bounces"] / null["touches"]
    real["excess"] = real["mean"] - real["chance"]
    return real.reset_index()


def walk_forward(freq, events_all):
    """Remake the choice each year-end and test it on the following year only."""
    touches = pd.read_parquet(RESULTS / f"touches_{freq}.parquet").query("shift == 0")
    kept, picks = {"own": [], "common": [], "all": []}, []
    for year in WALK_YEARS:
        cut = pd.Timestamp(year, 12, 31)
        null = pd.read_parquet(RESULTS / f"walk_{freq}_{year}.parquet").query("era == 'train'")
        pooled = null.groupby("n")[["touches", "bounces"]].sum()
        null = null.assign(chance=(null["bounces"] / null["touches"]).where(null["touches"] >= 30))
        null["chance"] = null["chance"].fillna(null["n"].map(pooled["bounces"] / pooled["touches"]))
        real = (
            touches[touches["done_date"] <= cut]
            .groupby(["symbol", "n"])["bounced"]
            .agg(touches="size", bounces="sum")
        )
        table = null[["symbol", "n", "chance"]].merge(real.reset_index(), on=["symbol", "n"])
        table["extra"] = table["bounces"] - table["chance"] * table["touches"]
        table["score"] = table["extra"] / (table["touches"] + SHRINK)
        own, common = choose(table, freq)
        picks.append(own.rename(year).to_frame().T.assign(common=common))
        following = events_all[events_all["touch_date"].dt.year == year + 1]
        following = following[following["symbol"].isin(own.index)]
        kept["own"].append(take(following, own))
        kept["common"].append(following[following["n"] == common])
        kept["all"].append(following)
    return {k: pd.concat(v) for k, v in kept.items()}, pd.concat(picks)


def main():
    sectors = members()["sector"]
    summary = {}
    for freq in ("W", "M"):
        table, events = rates(freq)
        table.to_parquet(RESULTS / f"rates_{freq}.parquet")
        train, test = (table[table["era"] == e] for e in ("train", "test"))
        own, common = choose(train, freq)
        own.to_csv(RESULTS / f"choice_{freq}.csv")
        later = events[events["era"] == "test"]
        later = later[later["symbol"].isin(own.index)]
        raw = train[train["touches"] >= MIN_TOUCHES[freq]].assign(
            rate=lambda d: d["bounces"] / d["touches"]
        )
        naive = raw.loc[raw.groupby("symbol")["rate"].idxmax()].set_index("symbol")["n"]
        result = compare(
            {
                "own SMA": take(later, own),
                f"common SMA {common}": later[later["n"] == common],
                "average of all nine": later,
                "highest raw bounce rate": take(later, naive),
            }
        )
        early = events[(events["era"] == "train") & events["symbol"].isin(own.index)]
        before = compare({"own SMA": take(early, own), f"common SMA {common}": early[early["n"] == common]})
        pooled = table.groupby(["era", "n"])[["touches", "bounces", "extra"]].sum()
        pooled["rate"], pooled["excess"] = (
            pooled["bounces"] / pooled["touches"],
            pooled["extra"] / pooled["touches"],
        )
        walked, picks = walk_forward(freq, events)
        picks.to_csv(RESULTS / f"walk_picks_{freq}.csv")
        walk = compare(walked)
        print(f"\n===== {freq}: {len(own)} stocks with a choice, common SMA {common}")
        print("choices:", own.value_counts().sort_index().to_dict())
        for title, frame in (
            ("in selection era", before),
            ("TEST", result),
            ("walk-forward", walk),
            ("pooled", pooled.reset_index()),
        ):
            print(title + "\n" + frame.round(3).to_string(index=False))
        stay = persistence(table)
        best_later = test[test["touches"] >= MIN_TOUCHES[freq]]
        best_later = best_later.loc[best_later.groupby("symbol")["score"].idxmax()].set_index("symbol")["n"]
        both = pd.concat([own.rename("a"), best_later.rename("b")], axis=1).dropna()
        same = (both["a"] == both["b"]).mean()
        guess = np.mean([(both["a"].to_numpy() == RNG.permutation(both["b"])).mean() for _ in range(2000)])
        print(
            "persistence",
            stay,
            "same SMA best later",
            round(same, 3),
            "by chance",
            round(guess, 3),
            len(both),
        )
        for title, frame in (("stocks", stock_spread(freq)), ("sectors", sector_spread(events, sectors))):
            frame.to_csv(RESULTS / f"spread_{title}_{freq}.csv", index=False)
            print("differences between", title, "\n", frame.round(3).to_string(index=False))
        shifted = placebo(freq)
        shifted.to_csv(RESULTS / f"placebo_{freq}.csv", index=False)
        print(
            shifted.pivot_table(index=["era", "n"], columns="shift", values="excess").round(3).to_string()
        )
        summary[freq] = {
            "common": common,
            "chosen": len(own),
            "test": result.to_dict("records"),
            "train": before.to_dict("records"),
            "walk": walk.to_dict("records"),
            "persistence": stay,
            "same": same,
            "same_chance": guess,
            "both": len(both),
        }
        pooled.reset_index().to_csv(RESULTS / f"pooled_{freq}.csv", index=False)
    (RESULTS / "summary.json").write_text(json.dumps(summary, indent=1, default=float))


if __name__ == "__main__":
    main()
