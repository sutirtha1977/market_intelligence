"""Pullback strategy: buy a held touch, sell a breakdown.

The main run starts in 2017. The same common-SMA rules are also run on 2007-2016,
to see whether differences between rules repeat.
"""

from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from research.sma_trend_support.analyse import choose, rates
from research.sma_trend_support.engine import ARM, PERIODS, atr, sma
from research.sma_trend_support.measure import RESULTS, SPLIT, Panel

COST = 0.0025
SLOTS = 20
RUNS = 40
ERAS = {"test": (SPLIT, pd.Timestamp("2026-12-29")), "early": (pd.Timestamp("2006-12-31"), SPLIT)}


def trades_for(freq, panel, n, mode, start, end):
    """Entry and exit dates for one SMA. mode: 'pullback' or 'trend' (no waiting)."""
    touches = pd.read_parquet(RESULTS / f"touches_{freq}.parquet").query("shift == 0 and n == @n")
    trends = pd.read_parquet(RESULTS / f"trends_{freq}.parquet").query("n == @n")
    states = pd.read_parquet(RESULTS / f"states_{freq}.parquet").query("n == @n and in_trend")
    column = {s: i for i, s in enumerate(panel.symbols)}
    first, last = np.datetime64(start), np.datetime64(end)
    rows = []
    close = panel.data["close"]
    line, width = sma(close, n), atr(*panel.ohlc)
    spans = [(t.symbol, t.start, t.end) for t in trends.itertuples()]
    spans += [
        (
            s.symbol,
            int(np.flatnonzero(panel.date[:, column[s.symbol]] == np.datetime64(s.start_date))[0]),
            None,
        )
        for s in states.itertuples()
    ]
    by_symbol = {s: g for s, g in touches.groupby("symbol")}
    still = states[states["touching"]]
    for symbol, a, b in spans:
        c = column[symbol]
        stop = panel.rows - 1 if b is None else b
        if mode == "pullback":
            g = by_symbol.get(symbol)
            if g is None and symbol not in set(still["symbol"]):
                continue
            signals = (
                []
                if g is None
                else [t for t, held in zip(g["touch"], g["held"], strict=True) if a <= t < stop and held]
            )
        else:
            signals = np.flatnonzero(close[a:stop, c] >= (line + ARM * width)[a:stop, c]) + a
        signals = [t for t in signals if first < panel.date[t, c] <= last]
        if not len(signals) or min(signals) + 1 >= panel.rows:
            continue
        entry = min(signals) + 1
        leave = None if b is None or b + 1 >= panel.rows else b + 1
        if panel.date[entry, c] > last:
            continue
        if leave is not None and panel.date[leave, c] > last:
            leave = None
        rows.append(
            (
                symbol,
                n,
                panel.date[min(signals), c],
                panel.date[entry, c],
                pd.NaT if leave is None else panel.date[leave, c],
            )
        )
    return pd.DataFrame(rows, columns=["symbol", "n", "signal", "entry_bar", "exit_bar"])


class Market:
    """Daily dividend-adjusted opens and closes on a shared calendar."""

    def __init__(self, start, end):
        daily = pd.read_parquet(RESULTS / "daily_clean.parquet")
        daily = daily[(daily["date"] > start - pd.Timedelta(days=10)) & (daily["date"] <= end)]
        self.close = daily.pivot(index="date", columns="symbol", values="total").sort_index()
        busy = self.close.notna().sum(axis=1) > 50
        self.close = self.close[busy].ffill()
        self.open = daily.pivot(index="date", columns="symbol", values="total_open").reindex(
            self.close.index
        )
        self.open = self.open.fillna(self.close)
        self.days = self.close.index
        self.start = int(np.searchsorted(self.days, np.datetime64(start), side="right"))

    def average(self, symbols):
        """Equal-weight holding of the listed stocks, rebalanced daily (used for matching dates)."""
        return (1 + self.close[symbols].pct_change().mean(axis=1).fillna(0)).cumprod()


def price_trades(trades, freq, market, symbols):
    """Fill at the open of the first session of the bar after the signal."""
    code = "W-SUN" if freq == "W" else "M"
    day = pd.Series(market.days, index=market.days)
    first = day.groupby(day.dt.to_period(code)).first()
    t = trades.copy()
    t["entry"] = t["entry_bar"].dt.to_period(code).map(first)
    t["exit"] = pd.to_datetime(t["exit_bar"]).dt.to_period(code).map(first)
    t["open_now"] = t["exit"].isna()
    t["exit"] = t["exit"].fillna(market.days[-1])
    index = market.average(symbols)
    # The index is measured close to close from the session before each fill.
    before = pd.Series(market.days, index=market.days).shift()
    out = []
    for r in t.itertuples():
        buy = market.open.at[r.entry, r.symbol] * (1 + COST)
        sell = market.close.at[r.exit, r.symbol] if r.open_now else market.open.at[r.exit, r.symbol]
        a, b = before[r.entry], r.exit if r.open_now else before[r.exit]
        out.append((sell * (1 - COST) / buy - 1, index[b] / index[a] - 1))
    t[["net", "same_dates"]] = out
    return t[t["exit"] > t["entry"]]


def portfolio(trades, market, rng, slots=SLOTS):
    """Daily value of a portfolio with a fixed number of equal slots."""
    cash, held, value, busy = 1.0, {}, [], []
    entries = {d: list(g.itertuples()) for d, g in trades.groupby("entry")}
    opens, closes = market.open.to_numpy(), market.close.to_numpy()
    where = {s: i for i, s in enumerate(market.close.columns)}
    worth = 1.0
    for d in range(market.start, len(market.days)):
        today = market.days[d]
        for symbol in [s for s, (_, leave) in held.items() if leave == today]:
            shares, _ = held.pop(symbol)
            cash += shares * opens[d, where[symbol]] * (1 - COST)
        fresh = [r for r in entries.get(today, []) if r.symbol not in held]
        for i in rng.permutation(len(fresh)):
            if len(held) >= slots:
                break
            r = fresh[i]
            size = min(cash, worth / slots)
            if size <= 0:
                break
            leave = None if r.open_now else r.exit
            held[r.symbol] = (size / (opens[d, where[r.symbol]] * (1 + COST)), leave)
            cash -= size
        worth = cash + sum(q * closes[d, where[s]] for s, (q, _) in held.items())
        value.append(worth)
        busy.append(1 - cash / worth)
    return pd.Series(value, index=market.days[market.start :]), float(np.mean(busy))


def measures(value):
    years = (value.index[-1] - value.index[0]).days / 365.25
    daily = value.pct_change().dropna()
    return {
        "cagr": (value.iloc[-1] / value.iloc[0]) ** (1 / years) - 1,
        "max_drawdown": (value / value.cummax() - 1).min(),
        "volatility": daily.std() * np.sqrt(250),
    }


def trade_line(t):
    """Trade summary; the interval resamples entry quarters."""
    gap = t["net"] - t["same_dates"]
    sums = gap.groupby(t["entry"].dt.to_period("Q")).agg(["sum", "size"]).to_numpy()
    rng = np.random.default_rng(5)
    pick = rng.integers(len(sums), size=(3000, len(sums)))
    draws = sums[pick, 0].sum(1) / sums[pick, 1].sum(1)
    return {
        "trades": len(t),
        "win_rate": (t["net"] > 0).mean(),
        "average_net": t["net"].mean(),
        "median_net": t["net"].median(),
        "months_held": (t["exit"] - t["entry"]).dt.days.mean() / 30.4,
        "vs_same_dates": gap.mean(),
        "vs_low": np.percentile(draws, 2.5),
        "vs_high": np.percentile(draws, 97.5),
    }


def job(freq, era):
    """All books for one timeframe and era."""
    start, end = ERAS[era]
    market = Market(start, end)
    panel = Panel(pd.read_parquet(RESULTS / f"bars_{freq}.parquet"))
    table, _ = rates(freq)
    own, _ = choose(table[table["era"] == "train"], freq)
    stocks = [s for s in own.index if s in market.close]
    curves, rows, books = {}, [], {}
    for mode in ("pullback", "trend"):
        by_n = {n: trades_for(freq, panel, n, mode, start, end) for n in PERIODS}
        if era == "test":
            books[f"own SMA, {mode}"] = pd.concat([g[g["symbol"].map(own) == n] for n, g in by_n.items()])
        for n in PERIODS:
            books[f"SMA {n}, {mode}"] = by_n[n][by_n[n]["symbol"].isin(stocks)]
    for name, trades in books.items():
        priced = price_trades(trades, freq, market, stocks)
        if name == "own SMA, pullback":
            priced.to_csv(RESULTS / f"trades_own_{freq}.csv", index=False)
        runs = [portfolio(priced, market, np.random.default_rng(k)) for k in range(RUNS)]
        stats = pd.DataFrame([measures(v) for v, _ in runs])
        rows.append(
            {
                "era": era,
                "freq": freq,
                "book": name,
                **trade_line(priced),
                **stats.mean().to_dict(),
                "cagr_low": stats["cagr"].quantile(0.05),
                "cagr_high": stats["cagr"].quantile(0.95),
                "invested": np.mean([b for _, b in runs]),
            }
        )
        curves[f"{era} {freq} {name}"] = pd.concat([v for v, _ in runs], axis=1).median(axis=1)
    # Buy once at the start and hold, no rebalancing.
    begin = market.days[market.start :]
    listed = [s for s in stocks if pd.notna(market.close.at[begin[0], s])]
    hold = (market.close.loc[begin, listed] / market.open.loc[begin[0], listed]).mean(axis=1)
    curves[f"{era} {freq} hold"] = hold
    rows.append(
        {"era": era, "freq": freq, "book": f"hold {len(listed)} equally", **measures(hold), "invested": 1.0}
    )
    return rows, curves


def nifty_fund():
    """NIFTYBEES with dividends; Yahoo misplaces its 2019 split by two sessions."""
    index = pd.read_parquet(RESULTS.parent / "data" / "index.parquet")
    series = index[index["symbol"] == "NIFTYBEES.NS"].set_index("date")["adj_close"].sort_index()
    series.loc["2019-12-19":"2019-12-20"] *= 10
    series = series[(series.index > SPLIT) & (series.index <= ERAS["test"][1])]
    return series / series.iloc[0]


def main():
    with ProcessPoolExecutor(4) as pool:
        done = list(pool.map(job, ("W", "M", "W", "M"), ("test", "test", "early", "early")))
    rows = [r for part, _ in done for r in part]
    curves = {k: v for _, part in done for k, v in part.items()}
    fund = nifty_fund()
    curves["NIFTYBEES"] = fund
    rows.append({"era": "test", "freq": "-", "book": "NIFTYBEES", **measures(fund), "invested": 1.0})
    out = pd.DataFrame(rows)
    out.to_csv(RESULTS / "strategy.csv", index=False)
    pd.DataFrame(curves).to_csv(RESULTS / "strategy_curves.csv")
    print(out.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
