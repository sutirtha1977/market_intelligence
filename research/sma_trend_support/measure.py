"""Detect every trend and touch, and the chance level for each stock and SMA."""

import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from research.sma_trend_support.engine import PERIODS, atr, detect, lagged, shuffle_bars, sma
from research.sma_trend_support.prices import load, make_bars

RESULTS = Path(__file__).parent / "results"
SPLIT = pd.Timestamp("2016-12-31")
BLOCK = {"W": 8, "M": 3}
SHIFTS = (-3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0)
WALK_YEARS = range(2012, 2026)


class Panel:
    """Bars of every stock as arrays aligned on the last bar."""

    def __init__(self, bars: pd.DataFrame):
        self.symbols = sorted(bars["symbol"].unique())
        size = bars.groupby("symbol").size()
        self.rows = int(size.max())
        shape = (self.rows, len(self.symbols))
        fields = ("open", "high", "low", "close", "total", "total_open", "volume")
        self.data = {f: np.full(shape, np.nan) for f in fields}
        self.date = np.full(shape, np.datetime64("NaT"), "datetime64[ns]")
        for c, (_, frame) in enumerate(bars.sort_values(["symbol", "date"]).groupby("symbol")):
            for f in fields:
                self.data[f][-len(frame) :, c] = frame[f]
            self.date[-len(frame) :, c] = frame["date"].to_numpy("datetime64[ns]")

    @property
    def ohlc(self):
        return self.data["high"], self.data["low"], self.data["close"]


def tally(events, cols, touch_ok, done_ok=None):
    """Count touches and bounces per stock for events passing the era masks."""
    touch, column, done, bounced = events
    stock = column % cols
    keep = touch_ok[touch, stock]
    if done_ok is not None:
        keep = keep & done_ok[done, stock]
    return (
        np.bincount(stock[keep], minlength=cols),
        np.bincount(stock[keep], weights=bounced[keep], minlength=cols),
    )


def chance_job(freq, copies, seed, shifts, split, bars_path):
    """Touch and bounce counts in shuffled prices, by era, SMA and shift."""
    panel = Panel(pd.read_parquet(bars_path))
    rng = np.random.default_rng(seed)
    cols = len(panel.symbols)
    test = panel.date > np.datetime64(split)
    train = ~test & ~np.isnat(panel.date)
    shuffled = shuffle_bars(*panel.ohlc, test.astype(int), BLOCK[freq], copies, rng)
    rows = []
    for n in PERIODS:
        for shift in shifts:
            events = detect(*shuffled, n, shift)
            for era, masks in (("train", (train, train)), ("test", (test, None))):
                touches, bounces = tally(events, cols, *masks)
                rows.append(
                    pd.DataFrame(
                        {
                            "symbol": panel.symbols,
                            "n": n,
                            "shift": shift,
                            "era": era,
                            "touches": touches,
                            "bounces": bounces,
                        }
                    )
                )
    return pd.concat(rows)


def run_chance(pool, freq, copies, shifts, split, seed, path):
    batch = 10
    jobs = [
        pool.submit(chance_job, freq, batch, seed + i, shifts, split, path) for i in range(copies // batch)
    ]
    return jobs


def collect(jobs):
    out = pd.concat([j.result() for j in jobs])
    return out.groupby(["symbol", "n", "shift", "era"], as_index=False)[["touches", "bounces"]].sum()


def real_events(freq, panel):
    """Every real touch and trend, for the unshifted line and the placebo lines."""
    high, low, close = panel.ohlc
    touches, trends, states = [], [], []
    width = atr(high, low, close)
    names = np.array(panel.symbols)
    for n in PERIODS:
        line = sma(close, n)
        ref = lagged(line, n)
        for shift in SHIFTS:
            events, trend, state = detect(high, low, close, n, shift, record=True)
            t, c, d, b = events
            touches.append(
                pd.DataFrame(
                    {
                        "freq": freq,
                        "n": n,
                        "shift": shift,
                        "symbol": names[c],
                        "touch": t,
                        "done": d,
                        "touch_date": panel.date[t, c],
                        "done_date": panel.date[d, c],
                        "bounced": b,
                        "held": close[t, c] >= line[t, c] + shift * width[t, c],
                        "depth": low[t, c] / line[t, c] - 1,
                    }
                )
            )
            if shift:
                continue
            for column, begin, end in trend:
                trends.append((freq, n, names[column], begin, end))
            last = len(close) - 1
            states.append(
                pd.DataFrame(
                    {
                        "freq": freq,
                        "n": n,
                        "symbol": names,
                        "in_trend": state["on"],
                        "touching": state["touching"],
                        "start_date": panel.date[state["start"], range(len(names))],
                        "date": panel.date[last],
                        "close": close[last],
                        "sma": line[last],
                        "atr": width[last],
                        "rising": line[last] > ref[last],
                    }
                )
            )
    trends = pd.DataFrame(trends, columns=["freq", "n", "symbol", "start", "end"])
    return pd.concat(touches), trends, pd.concat(states)


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    daily, log = load()
    log.to_csv(RESULTS / "price_adjustments.csv", index=False)
    daily.to_parquet(RESULTS / "daily_clean.parquet")
    with ProcessPoolExecutor(6) as pool:
        waiting = {}
        for freq in ("W", "M"):
            path = RESULTS / f"bars_{freq}.parquet"
            make_bars(daily, freq).drop(columns="period").to_parquet(path)
            seed = 1000 if freq == "W" else 2000
            waiting[f"chance_{freq}"] = run_chance(pool, freq, 200, (0.0,), SPLIT, seed, path)
            waiting[f"placebo_{freq}"] = run_chance(pool, freq, 30, SHIFTS, SPLIT, seed + 300, path)
            for year in WALK_YEARS:
                split = pd.Timestamp(year, 12, 31)
                waiting[f"walk_{freq}_{year}"] = run_chance(
                    pool, freq, 30, (0.0,), split, seed + 400 + year, path
                )
            parts = real_events(freq, Panel(pd.read_parquet(path)))
            for name, frame in zip(("touches", "trends", "states"), parts, strict=True):
                frame.to_parquet(RESULTS / f"{name}_{freq}.parquet")
        for name, jobs in waiting.items():
            collect(jobs).to_parquet(RESULTS / f"{name}.parquet")


if __name__ == "__main__":
    sys.exit(main())
