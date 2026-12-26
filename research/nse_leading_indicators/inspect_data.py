"""Read-only inspection of the yahoo_india_equity tables. Prints numbers only.

Run from the project root:
    .venv/bin/python -m research.nse_leading_indicators.inspect_data
"""

import numpy as np
import pandas as pd

from research.nse_leading_indicators.db import TABLES, frame

PRICE, SYMBOL, INDICATOR = TABLES["price"], TABLES["symbol"], TABLES["indicator"]
CHUNK = 300
EVENTS = {
    "INFY": ("2015-06-15", 2), "RELIANCE": ("2017-09-07", 2), "HDFCBANK": ("2025-08-26", 2),
    "KOTAKBANK": ("2026-01-14", 5), "NESTLEIND": ("2024-01-05", 10),
}
DEAD = ["JETAIRWAYS", "DHFL", "RCOM", "RELCAPITAL", "HDFC", "UJJIVAN", "IDFC"]


def show(title, value):
    print(f"\n### {title}")
    print(value.to_string() if hasattr(value, "to_string") else value, flush=True)


def coverage():
    show("Rows, symbols, dates by timeframe", frame(
        f"SELECT timeframe, count(*) n, count(DISTINCT symbol_id) symbols, min(date), max(date) "
        f"FROM {PRICE} GROUP BY 1 ORDER BY 1"))
    show("Symbols and distinct dates by year", frame(
        f"SELECT extract(year FROM date)::int y, timeframe tf, count(DISTINCT symbol_id) symbols, "
        f"count(DISTINCT date) dates FROM {PRICE} GROUP BY 1, 2").pivot(
        index="y", columns="tf", values=["symbols", "dates"]))
    show("Weekday of bar date (0=Sunday)", frame(
        f"SELECT timeframe, extract(dow FROM date)::int dow, count(*) n, count(DISTINCT date) dates "
        f"FROM {PRICE} GROUP BY 1, 2 ORDER BY 1, 2"))
    show("Indicator rows", frame(
        f"SELECT timeframe, count(*) n, count(DISTINCT symbol_id) symbols, min(date), max(date), "
        f"count(rs) rs_rows FROM {INDICATOR} GROUP BY 1 ORDER BY 1"))
    show("Duplicate keys / repeated symbols", frame(
        f"SELECT (SELECT count(*) FROM (SELECT 1 FROM {PRICE} WHERE timeframe='1d' "
        f"GROUP BY symbol_id, date HAVING count(*) > 1) a) dup_symbol_dates, "
        f"(SELECT count(*) FROM (SELECT 1 FROM {SYMBOL} GROUP BY upper(trim(symbol)) "
        f"HAVING count(*) > 1) b) repeated_symbols"))


def daily():
    symbols = frame(f"SELECT symbol_id, symbol FROM {SYMBOL} ORDER BY symbol_id")
    names = symbols.set_index("symbol_id")["symbol"]
    counts = frame(f"SELECT date, count(*) n, count(*) FILTER (WHERE volume > 0) traded "
                   f"FROM {PRICE} WHERE timeframe='1d' GROUP BY 1 ORDER BY 1")
    counts["date"] = pd.to_datetime(counts["date"])
    usual = counts["traded"].rolling(60, min_periods=1).median().shift(1).fillna(counts["traded"])
    good = counts["traded"] >= 0.5 * usual
    show("Dates where under half the usual number of stocks traded", counts[~good])
    sessions = pd.DatetimeIndex(counts.loc[good, "date"])
    show("Sessions by year", pd.Series(sessions.year).value_counts().sort_index())
    year_last = pd.Series(sessions, index=sessions.year).groupby(level=0).max()

    tally, moves, last, liquid, by_year, vol = {}, [], [], [], [], []
    ids = symbols["symbol_id"].tolist()
    for start in range(0, len(ids), CHUNK):
        d = frame(
            f"SELECT symbol_id, date, open, high, low, close, adj_close, volume, ttl_trd_qnty, "
            f"turnover_lacs, no_of_trades, deliv_qty, deliv_per, delv_pct "
            f"FROM {PRICE} WHERE timeframe='1d' "
            f"AND symbol_id BETWEEN %(a)s AND %(b)s ORDER BY symbol_id, date",
            {"a": ids[start], "b": ids[min(start + CHUNK, len(ids)) - 1]})
        d["date"] = pd.to_datetime(d["date"])
        o, h, l, c = (d[k] for k in ("open", "high", "low", "close"))
        g = d.groupby("symbol_id")
        d["ret"] = g["close"].pct_change(fill_method=None)
        d["adj_ret"] = g["adj_close"].pct_change(fill_method=None)
        d["prev_close"] = g["close"].shift()
        d["gap_days"] = g["date"].diff().dt.days
        tol = 0.0051  # prices are stored to 2 decimals
        real = d["date"].isin(sessions)
        flags = {
            "rows": pd.Series(True, index=d.index),
            "any null OHLC/adj/volume": d[["open", "high", "low", "close", "adj_close", "volume"]].isna().any(axis=1),
            "OHLC <= 0": (d[["open", "high", "low", "close"]] <= 0).any(axis=1),
            "adj_close <= 0": d["adj_close"] <= 0,
            "adj_close != close": (d["adj_close"] - c).abs() > tol,
            "zero volume": d["volume"] == 0,
            "zero volume, price unchanged": (d["volume"] == 0) & (d["ret"] == 0),
            "zero volume on a real session": (d["volume"] == 0) & real,
            "O=H=L=C": (o == h) & (h == l) & (l == c),
            "high < open or close (any)": (h < o) | (h < c),
            "low > open or close (any)": (l > o) | (l > c),
            "high < open/close by > 1 paisa": (h < o - .0151) | (h < c - .0151),
            "low > open/close by > 1 paisa": (l > o + .0151) | (l > c + .0151),
            "high < low": h < l,
            "close move > +35%": d["ret"] > .35,
            "close move < -35%": d["ret"] < -.35,
            "adj_close move beyond 35%": d["adj_ret"].abs() > .35,
            "moves > 35% after a gap over 10 days": (d["ret"].abs() > .35) & (d["gap_days"] > 10),
            "weekend date": d["date"].dt.dayofweek >= 5,
            "date is not a real session": ~real,
            "close below 1 rupee": c < 1,
            "bhavcopy quantity present": d["ttl_trd_qnty"] > 0,
            "turnover present": d["turnover_lacs"] > 0,
            "trades present": d["no_of_trades"] > 0,
            "delivery qty present": d["deliv_qty"] > 0,
            "delivery % present": d["deliv_per"] > 0,
            "legacy delv_pct non-zero": d["delv_pct"].fillna(0) != 0,
            "legacy delv_pct null": d["delv_pct"].isna(),
        }
        for key, mask in flags.items():
            tally[key] = tally.get(key, 0) + int(mask.sum())
        big = d[d["ret"].abs() > .35]
        moves.append(big[["symbol_id", "date", "prev_close", "close", "ret", "adj_ret", "volume", "gap_days"]])
        by_year.append(pd.DataFrame({
            "y": d["date"].dt.year, "rows": 1, "zero_vol": d["volume"] == 0,
            "big_moves": d["ret"].abs() > .35, "deliv": d["deliv_per"] > 0,
            "bad_ohlc": flags["high < open or close (any)"] | flags["low > open or close (any)"],
        }).groupby("y").sum())
        last.append(g["date"].agg(["min", "max", "size"]))

        # Trailing 60 own bars and own history length, read at each year's last session.
        d["value"] = c * d["volume"]
        d["med60"] = g["value"].transform(lambda s: s.rolling(60, min_periods=60).median())
        d["age"] = g.cumcount() + 1
        liquid.append(d.loc[d["date"].isin(year_last), ["symbol_id", "date", "med60", "age"]])

        # Bhavcopy figures are as traded, so these ratios show any later adjustment.
        q = d[(d["ttl_trd_qnty"] > 0) & (d["volume"] > 0) & (d["turnover_lacs"] > 0) & (c > 0)]
        vol.append(pd.DataFrame({
            "symbol_id": q["symbol_id"], "date": q["date"],
            "price_ratio": (q["turnover_lacs"] * 1e5 / q["ttl_trd_qnty"] / q["close"]).astype("float32"),
            "volume_ratio": (q["volume"] / q["ttl_trd_qnty"]).astype("float32"),
        }))
        del d, g, q, flags

    show("Daily bar checks", pd.Series(tally))
    show("By year", pd.concat(by_year).groupby(level=0).sum())
    m = pd.concat(moves)
    m.insert(1, "symbol", m["symbol_id"].map(names))
    # log scale, so a -90% fall and a +900% rise rank alike
    m["log"] = np.log1p(m["ret"]).abs()
    show(f"Moves beyond 35%: {len(m)} in {m['symbol_id'].nunique()} symbols; 20 largest by percent",
         m.sort_values("ret", key=abs, ascending=False).head(20).drop(columns="log"))
    show("20 largest by log size (treats falls and rises alike)",
         m.sort_values("log", ascending=False).head(20).drop(columns="log"))
    show("20 largest falls", m.sort_values("ret").head(20).drop(columns="log"))
    recent = m[m["date"] >= "2016-01-01"]
    show(f"Moves beyond 35% since 2016: {len(recent)}; 20 largest by log size",
         recent.sort_values("log", ascending=False).head(20).drop(columns="log"))

    span = pd.concat(last)
    end = sessions.max()
    stale = span[span["max"] < end - pd.Timedelta(days=60)].copy()
    stale.insert(0, "symbol", stale.index.map(names))
    show(f"Symbols with daily rows {len(span)}, without {len(set(ids) - set(span.index))}; last session {end.date()}; "
         f"ending more than 60 days earlier: {len(stale)}", stale.sort_values("max"))
    show("Bars per symbol", span["size"].describe())
    show("Symbols by first year", span["min"].dt.year.value_counts().sort_index())

    liq = pd.concat(liquid)
    liq["y"] = liq["date"].dt.year
    ok = (liq["med60"] >= 1e7) & (liq["age"] >= 240)
    show("Liquid universe at each year's last session", pd.DataFrame({
        "session": year_last, "symbols_with_bar": liq.groupby("y").size(),
        "history_240": liq[liq["age"] >= 240].groupby("y").size(),
        "median_value_1cr": liq[liq["med60"] >= 1e7].groupby("y").size(),
        "both": liq[ok].groupby("y").size()}))

    v = pd.concat(vol)
    show("As-traded average price / close, and Yahoo volume / as-traded quantity",
         v[["price_ratio", "volume_ratio"]].describe(percentiles=[.01, .05, .25, .5, .75, .95, .99]))
    v["price_adjusted"] = v["price_ratio"] > 1.4
    v["volume_adjusted"] = v["volume_ratio"] > 1.4
    show("Rows: price adjusted vs volume adjusted (threshold 1.4)",
         pd.crosstab(v["price_adjusted"], v["volume_adjusted"]))
    v["both_ratio"] = v["volume_ratio"] / v["price_ratio"]
    show("volume ratio / price ratio where price is adjusted (1 = same basis)",
         v.loc[v["price_adjusted"], "both_ratio"].describe(percentiles=[.05, .25, .5, .75, .95]))
    odd = v[(v["price_ratio"] < .7) | (v["price_adjusted"] & ~v["both_ratio"].between(.7, 1.4))]
    show("Symbols with the most rows on inconsistent price/volume bases",
         odd["symbol_id"].map(names).value_counts().head(25))
    show("Inconsistent rows / symbols", f"{len(odd)} / {odd['symbol_id'].nunique()} of {len(v)}")


def events():
    for symbol, (day, factor) in EVENTS.items():
        d = frame(
            f"SELECT p.date, open, high, low, close, adj_close, volume, ttl_trd_qnty, turnover_lacs "
            f"FROM {PRICE} p JOIN {SYMBOL} s USING (symbol_id) WHERE s.symbol=%(s)s AND timeframe='1d' "
            f"AND p.date BETWEEN %(d)s::date - 90 AND %(d)s::date + 90 ORDER BY 1", {"s": symbol, "d": day})
        if d.empty:
            show(symbol, "no rows")
            continue
        d["date"] = pd.to_datetime(d["date"])
        pre, post = d[d["date"] < day].tail(40), d[d["date"] >= day].head(40)
        w = pd.concat([pre, post])
        w["overnight"] = w["open"] / w["close"].shift() - 1
        w["ret"] = w["close"].pct_change()
        w["raw_avg"] = w["turnover_lacs"] * 1e5 / w["ttl_trd_qnty"].where(w["ttl_trd_qnty"] > 0)
        w["close_in_range"] = w["close"].between(w["low"] - .011, w["high"] + .011)
        show(f"{symbol} {day} {factor}-for-1", pd.DataFrame({
            side: {"sessions": len(x), "first": x["date"].min().date(), "last": x["date"].max().date(),
                   "median close": x["close"].median(), "median adj_close": x["adj_close"].median(),
                   "median open": x["open"].median(), "median high": x["high"].median(),
                   "median low": x["low"].median(), "median volume": x["volume"].median(),
                   "median as-traded qty": x["ttl_trd_qnty"].median(),
                   "median as-traded avg price": x["raw_avg"].median(),
                   "median as-traded/close": (x["raw_avg"] / x["close"]).median(),
                   "median volume/as-traded qty": (x["volume"] / x["ttl_trd_qnty"].where(x["ttl_trd_qnty"] > 0)).median(),
                   "zero volume": (x["volume"] == 0).sum(), "closes in H-L": x["close_in_range"].sum()}
            for side, x in (("before", w[w["date"] < day]), ("after", w[w["date"] >= day]))}))
        print("largest |open/prev close-1|", round(w["overnight"].abs().max(), 4),
              "| largest |close move|", round(w["ret"].abs().max(), 4))
        print("closes before:", pre["close"].round(2).tolist())
        print("closes after: ", post["close"].round(2).tolist())


def delisted():
    show("Named delisted or merged stocks", frame(
        f"SELECT s.symbol, s.name, s.series, min(p.date), max(p.date), count(p.date) FROM {SYMBOL} s "
        f"LEFT JOIN {PRICE} p ON p.symbol_id=s.symbol_id AND p.timeframe='1d' "
        f"WHERE s.symbol = ANY(%(d)s) OR s.name ~* '(jet airways|dewan housing|reliance (comm|capital)"
        f"|housing development finance|ujjivan|\\midfc\\M)' GROUP BY 1, 2, 3 ORDER BY 1", {"d": DEAD}))


if __name__ == "__main__":
    pd.set_option("display.width", 220, "display.max_rows", 500, "display.max_columns", 50)
    coverage()
    events()
    delisted()
    daily()
