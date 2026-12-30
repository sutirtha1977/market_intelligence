"""Added after the first results: other thresholds, a stricter match and hindsight.

None of this changes the pass rules in METHODOLOGY.md.
"""

import numpy as np
import pandas as pd

from research.level_breaks.analyse import SIGNS, interval, side_frame
from research.level_breaks.breaks import LEVELS, RESULTS

# name: (gap in ATR, body in ATR, volume multiple)
RULES = {
    "loose": (0.25, 0.5, 1.5),
    "main": (0.5, 1.0, 2.0),
    "strict": (0.75, 1.5, 3.0),
}


def matched(f, b, flag, keys, side):
    """Break share minus the matched no-break share, with its interval."""
    base = f[~f[f"any_{side}"]].groupby(keys)[flag].mean().rename("c")
    m = b.join(base, on=keys).dropna(subset="c")
    diff = (m[flag].astype(float) - m["c"]) * 100
    out = interval(diff, pd.Series(1.0, m.index), m["quarter"])
    return dict(matched=len(m), share_m=m[flag].mean() * 100, control=m["c"].mean() * 100) | out


def main() -> None:
    d = pd.read_parquet(RESULTS / "days.parquet")
    rows, hindsight = [], []
    for side, s in SIGNS.items():
        f = side_frame(d, side)
        f = f[f["year"] >= 2017]
        f["month"] = f["date"].dt.to_period("M").astype(str)
        # Distance beyond the 20 SMA at the close, so controls are equally stretched.
        f["stretch"] = np.clip(np.floor((f["close"] / f["sma"] - 1) / f["atr"] * s / 0.5), -8, 12)
        for rule, (gap, body, heavy) in RULES.items():
            f["g"] = f["gap"] * s >= gap
            f["v"] = (f["body"] * s >= body) & (f["vol_ratio"] >= heavy)
            f["e"] = f["g"] | f["v"]
            for level in LEVELS:
                b = f[f[f"{level}_{side}"].notna()]
                for flag in "gve":
                    for match, keys in {
                        "date+move": ["date", "bin"],
                        "month+move": ["month", "bin"],
                        "month+move+stretch": ["month", "bin", "stretch"],
                    }.items():
                        rows.append(
                            dict(rule=rule, side=side, level=level, kind=flag, match=match)
                            | dict(breaks=len(b), share=b[flag].mean() * 100)
                            | matched(f, b, flag, keys, side)
                        )
                if rule == "main":
                    b = b[b["ret10"].notna()]
                    r = b["ret10"] * s
                    best = r >= r.quantile(0.9)
                    worst = r <= r.quantile(0.1)
                    hindsight.append(
                        dict(side=side, level=level, all=b["e"].mean() * 100)
                        | dict(best=b["e"][best].mean() * 100, worst=b["e"][worst].mean() * 100)
                        | dict(quiet=(b["vol_ratio"] < 1).mean() * 100)
                    )
    pd.DataFrame(rows).to_csv(RESULTS / "robust.csv", index=False)
    pd.DataFrame(hindsight).to_csv(RESULTS / "hindsight.csv", index=False)


if __name__ == "__main__":
    main()
