"""Length, bounces, drawdown and recovery of each trend, and what follows a breakdown."""

import numpy as np
import pandas as pd

from research.sma_trend_support.engine import PERIODS, atr, lagged, sma
from research.sma_trend_support.measure import RESULTS, SPLIT, Panel

HORIZON = {"W": 52, "M": 12}
DROP = 0.15


def survival_median(time, seen):
    """Kaplan-Meier median, so cases still waiting are not ignored. NaN if never half."""
    frame = pd.DataFrame({"t": time, "seen": seen}).sort_values("t")
    left = 1.0
    for t, group in frame.groupby("t"):
        left *= 1 - group["seen"].sum() / (frame["t"] >= t).sum()
        if left <= 0.5:
            return float(t)
    return np.nan


def describe(freq, market):
    panel = Panel(pd.read_parquet(RESULTS / f"bars_{freq}.parquet"))
    high, low, close = panel.ohlc
    width = atr(high, low, close)
    trends = pd.read_parquet(RESULTS / f"trends_{freq}.parquet")
    touches = pd.read_parquet(RESULTS / f"touches_{freq}.parquet").query("shift == 0 and bounced")
    wins = touches.groupby(["n", "symbol"])["touch"].apply(np.array).to_dict()
    column = {s: i for i, s in enumerate(panel.symbols)}
    volume = panel.data["volume"]
    rows = []
    for n in PERIODS:
        line = sma(close, n)
        ref = lagged(line, n)
        for trend in trends[trends["n"] == n].itertuples():
            c, a, b = column[trend.symbol], trend.start, trend.end
            path = close[a : b + 1, c]
            peak = np.maximum.accumulate(path)
            after = close[b + 1 :, c]
            back = np.flatnonzero(after > line[b + 1 :, c])
            regained = np.flatnonzero(after >= peak[-1])
            fell = np.flatnonzero(after <= path[-1] * (1 - DROP))
            first_up = regained[0] if regained.size else np.inf
            first_down = fell[0] if fell.size else np.inf
            year = after[: HORIZON[freq]]
            touched = wins.get((n, trend.symbol), np.array([]))
            rows.append(
                {
                    "freq": freq,
                    "n": n,
                    "symbol": trend.symbol,
                    "start": panel.date[a, c],
                    "end": panel.date[b, c],
                    "bars": b - a,
                    "bounces": int(((touched >= a) & (touched <= b)).sum()),
                    "gain": path[-1] / path[0] - 1,
                    "peak_gain": peak[-1] / path[0] - 1,
                    "worst_drawdown": (path[:-1] / peak[:-1] - 1).min(),
                    "peak_to_break": path[-1] / peak[-1] - 1,
                    "further_fall": year.min() / path[-1] - 1 if len(year) == HORIZON[freq] else np.nan,
                    "sma_wait": back[0] + 1 if back.size else len(after),
                    "sma_seen": back.size > 0,
                    "peak_wait": regained[0] + 1 if regained.size else len(after),
                    "peak_seen": regained.size > 0,
                    "genuine": np.nan if first_up == first_down else float(first_down < first_up),
                    "depth_atr": (line[b, c] - path[-1]) / width[b, c],
                    "sma_falling": line[b, c] < ref[b, c],
                    "heavy_volume": volume[b, c] > 1.5 * np.nanmean(volume[max(0, b - 20) : b, c]),
                    "market_up": bool(market.asof(panel.date[b, c])),
                }
            )
    return pd.DataFrame(rows)


def table(frame):
    def one(g):
        return pd.Series(
            {
                "trends": len(g),
                "stocks": g["symbol"].nunique(),
                "median_bars": g["bars"].median(),
                "mean_bars": g["bars"].mean(),
                "bounces_per_trend": g["bounces"].mean(),
                "no_bounce": (g["bounces"] == 0).mean(),
                "three_plus": (g["bounces"] >= 3).mean(),
                "median_gain": g["gain"].median(),
                "worst_drawdown": g["worst_drawdown"].median(),
                "peak_to_break": g["peak_to_break"].median(),
                "further_fall": g["further_fall"].median(),
                "bars_to_sma": survival_median(g["sma_wait"], g["sma_seen"]),
                "bars_to_peak": survival_median(g["peak_wait"], g["peak_seen"]),
                "genuine": g["genuine"].mean(),
            }
        )

    return frame.groupby("n").apply(one)


def main():
    market = pd.read_parquet(RESULTS.parent / "data" / "index.parquet").query("symbol == '^NSEI'")
    market = market.set_index("date")["close"].sort_index()
    market = market > market.rolling(200).mean()
    for freq in ("W", "M"):
        frame = describe(freq, market)
        frame.to_parquet(RESULTS / f"trend_stats_{freq}.parquet")
        out = table(frame)
        out.to_csv(RESULTS / f"trend_table_{freq}.csv")
        print(freq, "\n", out.round(3).to_string())
        frame["era"] = np.where(frame["end"] > SPLIT, "test", "train")
        frame["deep"] = frame["depth_atr"] > 1
        frame = frame[frame["end"] >= "2008-07-01"]  # the index average needs 200 sessions
        rows = []
        for sign in ("deep", "sma_falling", "heavy_volume", "market_up"):
            g = frame.groupby(["era", sign])["genuine"].agg(["count", "mean"]).unstack(sign)
            rows.append(g.assign(sign=sign).reset_index())
            rows[-1].columns = ["era", "no_count", "yes_count", "no", "yes", "sign"]
        signs = pd.concat(rows)
        signs.to_csv(RESULTS / f"break_signs_{freq}.csv", index=False)
        print(signs.round(3).to_string(index=False))
        touch = pd.read_parquet(RESULTS / f"touches_{freq}.parquet").query("shift == 0")
        # Touches that did not already break down on the same bar.
        touch = touch[touch["touch"] < touch["done"]]
        touch["era"] = np.where(touch["touch_date"] > SPLIT, "test", "train")
        print(touch.groupby(["era", "held"])["bounced"].agg(["size", "mean"]).round(3).to_string())


if __name__ == "__main__":
    main()
