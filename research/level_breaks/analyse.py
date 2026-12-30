"""Matched comparisons and quarter-resampled intervals."""

import numpy as np
import pandas as pd

from research.level_breaks.breaks import LEVELS, RESULTS, load
from research.level_breaks.outcomes import add_outcomes

ERAS = {"2005-16": (2005, 2016), "2017-26": (2017, 2026)}
SIGNS = {"up": 1, "down": -1}
WIDE = 100 * (1 - 0.05 / 12)
RUNS = 4000


def interval(num: pd.Series, den: pd.Series, quarter: pd.Series, num2=None, den2=None):
    """Mean num/den (minus num2/den2) with 95% and 99.6% quarter-resampled intervals."""
    parts = [num, den] + ([num2, den2] if num2 is not None else [])
    q = pd.concat(parts, axis=1).groupby(quarter).sum().to_numpy(float)

    def stat(t):
        out = t[..., 0] / t[..., 1]
        return out - t[..., 2] / t[..., 3] if q.shape[1] == 4 else out

    rng = np.random.default_rng(7)
    draws = stat(q[rng.integers(len(q), size=(RUNS, len(q)))].sum(axis=1))
    a = (100 - WIDE) / 2
    lo, l95, h95, hi = np.nanpercentile(draws, [a, 2.5, 97.5, 100 - a])
    return dict(diff=stat(q.sum(axis=0)), lo95=l95, hi95=h95, lo=lo, hi=hi)


def move_bin(x: pd.Series) -> pd.Series:
    """0.25 ATR bins up to 3, then 3-4 and 4+."""
    return np.floor(x / 0.25).where(x < 3, np.where(x < 4, 12, 13))


def side_frame(d: pd.DataFrame, side: str) -> pd.DataFrame:
    """Eligible days that moved in the given direction, with side-neutral column names."""
    s = SIGNS[side]
    f = d[d["ok"] & (d["move"] * s > 0)].copy()
    f["size"] = f["move"] * s
    f["bin"] = move_bin(f["size"])
    f["is_gap"], f["is_super"] = f[f"gap_{side}"], f[f"super_{side}"]
    f["either"] = f["is_gap"] | f["is_super"]
    f["heavy"] = f["vol_ratio"] >= 2
    f["quarter"] = f["date"].dt.year * 4 + f["date"].dt.quarter
    f["year"] = f["date"].dt.year
    return f


def shares(f: pd.DataFrame, side: str, level: str) -> list[dict]:
    """Question 1: share of break types against matched non-break days."""
    s, rows = SIGNS[side], []
    flags = ["is_gap", "is_super", "either", "heavy"]
    control = f[~f[f"any_{side}"]].groupby(["date", "bin"])[flags].mean().add_suffix("_c")
    b = f[f[f"{level}_{side}"].notna()].join(control, on=["date", "bin"])
    b["through"] = (b["open"] - b[f"{level}_{side}"]) * s > 0
    for era, (a, z) in ERAS.items():
        e = b[b["year"].between(a, z)]
        m = e[e["either_c"].notna()]
        for flag in flags:
            gap = (m[flag].astype(float) - m[flag + "_c"]) * 100
            rows.append(
                dict(level=level, side=side, era=era, kind=flag, breaks=len(e), matched=len(m))
                | dict(share=e[flag].mean() * 100, matched_share=m[flag].mean() * 100)
                | dict(control=m[flag + "_c"].mean() * 100, open_beyond=e["through"].mean() * 100)
                | interval(gap, pd.Series(1.0, m.index), m["quarter"])
            )
    return rows


def follow(f: pd.DataFrame, side: str, level: str) -> list[dict]:
    """Question 2: returns and holding by break type."""
    s, rows = SIGNS[side], []
    b = f[f[f"{level}_{side}"].notna()].copy()
    line = b[f"{level}_{side}"]
    b["hold"] = ((b["min10"] > line) if s > 0 else (b["max10"] < line)) * 100.0
    b.loc[b["min10"].isna(), "hold"] = np.nan
    b["dist"] = move_bin((b["close"] - line) * s / (b["atr"] * b["prev"]))
    plain = f[~f[f"any_{side}"]]
    for era, (a, z) in ERAS.items():
        e, c = b[b["year"].between(a, z)], plain[plain["year"].between(a, z)]
        for kind in ("is_gap", "is_super", "either"):
            for h in (5, 10, 20):
                r = e[f"ret{h}"] * s
                t, o = e[kind] & r.notna(), ~e["either"] & r.notna()
                rows.append(
                    dict(level=level, side=side, era=era, kind=kind, test=f"ret{h}", n=t.sum())
                    | dict(value=r[t].mean(), other=r[o].mean(), win=(r[t] > 0).mean() * 100)
                    | dict(win_other=(r[o] > 0).mean() * 100)
                    | interval(r.where(t, 0), t * 1.0, e["quarter"], r.where(o, 0), o * 1.0)
                )
            # The same candle without a break, equal move size and quarter.
            base = (c["ret10"] * s)[c[kind]].groupby([c["quarter"], c["bin"]]).mean().rename("c")
            t = e[e[kind] & e["ret10"].notna()].join(base, on=["quarter", "bin"]).dropna(subset="c")
            rows.append(
                dict(level=level, side=side, era=era, kind=kind, test="ret10_vs_no_break", n=len(t))
                | dict(value=(t["ret10"] * s).mean(), other=t["c"].mean())
                | interval(t["ret10"] * s - t["c"], pd.Series(1.0, t.index), t["quarter"])
            )
            o = e[~e["either"]].groupby(["quarter", "dist"])["hold"].mean().rename("c")
            t = e[e[kind] & e["hold"].notna()].join(o, on=["quarter", "dist"])
            raw, t = t["hold"].mean(), t.dropna(subset="c")
            rows.append(
                dict(level=level, side=side, era=era, kind=kind, test="hold", n=len(t))
                | dict(raw=raw, raw_other=e.loc[~e["either"], "hold"].mean())
                | dict(value=t["hold"].mean(), other=t["c"].mean())
                | interval(t["hold"] - t["c"], pd.Series(1.0, t.index), t["quarter"])
            )
    return rows


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    d = add_outcomes(load())
    d.to_parquet(RESULTS / "days.parquet")
    q1, q2 = [], []
    for side in SIGNS:
        f = side_frame(d, side)
        for level in LEVELS:
            q1 += shares(f, side, level)
            q2 += follow(f, side, level)
        for k in (-2, -1, 1, 2):
            q1 += shares(f, side, f"placebo{k:+d}")
    pd.DataFrame(q1).to_csv(RESULTS / "shares.csv", index=False)
    pd.DataFrame(q2).to_csv(RESULTS / "follow.csv", index=False)


if __name__ == "__main__":
    main()
