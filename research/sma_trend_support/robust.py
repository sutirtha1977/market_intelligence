"""Repeat the main test with other definitions of touch, bounce and breakdown."""

from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from research.sma_trend_support import engine
from research.sma_trend_support.engine import PERIODS, atr, lagged, scan, shuffle_bars, sma
from research.sma_trend_support.measure import BLOCK, RESULTS, SPLIT, Panel

# arm, near, break, and whether distances are in ATR or a fixed 5% of price
VARIANTS = {
    "main": (1.5, 0.25, 0.5, "atr"),
    "wide break": (1.5, 0.25, 1.0, "atr"),
    "any close below": (1.5, 0.25, 0.0, "atr"),
    "bigger bounce": (2.5, 0.25, 1.0, "atr"),
    "small bounce": (1.0, 0.25, 0.5, "atr"),
    "fixed percent": (1.6, 0.4, 0.6, "percent"),
}
COPIES = 60


def job(freq, name):
    engine.ARM, engine.NEAR, engine.BREAK, unit = VARIANTS[name]
    panel = Panel(pd.read_parquet(RESULTS / f"bars_{freq}.parquet"))
    cols = len(panel.symbols)
    test = panel.date > np.datetime64(SPLIT)
    train = ~test & ~np.isnat(panel.date)
    eras = test.astype(int)

    def count(prices):
        """Touches and bounces per SMA, era and stock."""
        out = []
        for n in PERIODS:
            line = sma(prices[2], n)
            width = atr(*prices) if unit == "atr" else 0.05 * prices[2]
            touch, column, done, won = scan(*prices, line, lagged(line, n), width)
            stock = column % cols
            cells = []
            for keep in (train[touch, stock] & train[done, stock], test[touch, stock]):
                cells += [
                    np.bincount(stock[keep], minlength=cols),
                    np.bincount(stock[keep], weights=won[keep], minlength=cols),
                ]
            out.append(cells)
        return np.array(out, float)

    # Ten copies at a time, to keep memory small.
    fake = sum(
        count(shuffle_bars(*panel.ohlc, eras, BLOCK[freq], 10, np.random.default_rng(11 + k)))
        for k in range(COPIES // 10)
    )
    data = np.concatenate([count(panel.ohlc), fake], axis=1)  # SMA, cell, stock
    result = {}
    extra, size = [], []
    for e in (0, 2):
        real_n, real_w, fake_n, fake_w = data[:, e], data[:, e + 1], data[:, e + 4], data[:, e + 5]
        pooled = fake_w.sum(1, keepdims=True) / np.maximum(fake_n.sum(1, keepdims=True), 1)
        chance = np.where(fake_n >= 30, fake_w / np.maximum(fake_n, 1), pooled)
        extra.append(real_w - chance * real_n)
        size.append(real_n)
    score = np.where(size[0] >= (5 if freq == "W" else 3), extra[0] / (size[0] + 10), -np.inf)
    has = np.isfinite(score.max(0))
    pick = score.argmax(0)[has]
    who = np.flatnonzero(has)
    for era, label in ((0, "early"), (1, "later")):
        result[f"own_{label}"] = extra[era][pick, who].sum() / size[era][pick, who].sum()
        result[f"all_{label}"] = extra[era].sum() / size[era].sum()
    return {"freq": freq, "variant": name, "stocks": int(has.sum()), **result}


def main():
    pairs = [(f, v) for f in ("W", "M") for v in VARIANTS]
    with ProcessPoolExecutor(3) as pool:
        out = pd.DataFrame(pool.map(job, *zip(*pairs, strict=True)))
    out.to_csv(RESULTS / "robustness.csv", index=False)
    print(out.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
