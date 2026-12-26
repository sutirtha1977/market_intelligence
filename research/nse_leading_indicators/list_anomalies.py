"""List price anomalies in the yahoo_india_equity tables. The database is only read.

Run from the project root:
    .venv/bin/python -m research.nse_leading_indicators.list_anomalies
Writes CSV files to research/nse_leading_indicators/out/anomalies/.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from research.nse_leading_indicators.db import TABLES, frame

PRICE, SYMBOL = TABLES["price"], TABLES["symbol"]
OUT = Path(__file__).resolve().parent / "out" / "anomalies"
CHUNK = 300
LIMIT = 0.35


def daily(ids):
    d = frame(
        f"SELECT symbol_id, date, open, high, low, close, adj_close, volume, ttl_trd_qnty, turnover_lacs "
        f"FROM {PRICE} WHERE timeframe='1d' AND symbol_id BETWEEN %(a)s AND %(b)s ORDER BY symbol_id, date",
        {"a": ids[0], "b": ids[-1]})
    d["date"] = pd.to_datetime(d["date"])
    return d


def moves(d):
    g = d.groupby("symbol_id")
    c = d["close"]
    x = d.copy()
    x["prev_date"], x["prev_close"], x["prev_volume"] = g["date"].shift(), g["close"].shift(), g["volume"].shift()
    x["move"] = g["close"].pct_change(fill_method=None)
    x["bar_no"], x["bars_left"] = g.cumcount() + 1, g.cumcount(ascending=False)
    for k in (2, 3, 6, 11, 21):
        x[f"close_{k}_before"] = g["close"].shift(k)
    for k in (1, 2, 5, 10, 20):
        x[f"close_{k}_after"] = g["close"].shift(-k)
    x["med20_before"] = g["close"].transform(lambda s: s.rolling(20, min_periods=1).median().shift())
    x["med20_after"] = g["close"].transform(lambda s: s[::-1].rolling(20, min_periods=1).median()[::-1])
    x["med_value60_before"] = (c * d["volume"]).groupby(d["symbol_id"]).transform(
        lambda s: s.rolling(60, min_periods=1).median().shift())
    x["traded_20_before"] = (d["volume"] > 0).groupby(d["symbol_id"]).transform(
        lambda s: s.astype(float).rolling(20, min_periods=1).sum().shift())
    return x[x["move"].abs() > LIMIT]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    names = frame(f"SELECT symbol_id, symbol, name FROM {SYMBOL} ORDER BY symbol_id")
    ids = names["symbol_id"].tolist()
    big, ohlc, per_symbol, per_date = [], [], [], []
    for start in range(0, len(ids), CHUNK):
        d = daily(ids[start:start + CHUNK])
        big.append(moves(d))
        top, bottom = d[["open", "close"]].max(axis=1), d[["open", "close"]].min(axis=1)
        d["ohlc_miss"] = np.maximum((top - d["high"]) / top, (d["low"] - bottom) / bottom).clip(lower=0)
        ohlc.append(d[(d["ohlc_miss"] > .01) | (d["high"] < d["low"])
                      | (d[["open", "high", "low", "close"]] <= 0).any(axis=1)])
        d["zero"] = d["volume"] == 0
        d["traded_date"] = d["date"].where(~d["zero"])
        per_symbol.append(d.groupby("symbol_id").agg(
            first_bar=("date", "min"), last_bar=("date", "max"), last_traded=("traded_date", "max"),
            bars=("date", "size"), zero_volume_bars=("zero", "sum"),
            adj_close_not_positive=("adj_close", lambda s: int((s <= 0).sum()))))
        per_date.append(d.groupby("date").agg(rows=("zero", "size"), traded=("zero", lambda s: int((~s).sum()))))
        print(start + CHUNK, flush=True)

    m = names.merge(pd.concat(big), on="symbol_id").drop(columns="symbol_id")
    m.to_csv(OUT / "moves.csv", index=False)
    o = names.merge(pd.concat(ohlc), on="symbol_id").drop(columns=["symbol_id", "name"])
    o.to_csv(OUT / "ohlc.csv", index=False)

    s = names.set_index("symbol_id").join(pd.concat(per_symbol))
    weeks = frame(f"SELECT symbol_id, count(*) weekly_not_monday FROM {PRICE} "
                  f"WHERE timeframe='1wk' AND extract(isodow FROM date) <> 1 GROUP BY 1").set_index("symbol_id")
    s = s.join(weeks)
    s.to_csv(OUT / "symbols.csv", index=False)

    t = pd.concat(per_date).groupby(level=0).sum()
    t["usual_traded"] = t["traded"].rolling(41, center=True, min_periods=5).median()
    t[t["traded"] < .5 * t["usual_traded"]].to_csv(OUT / "dates.csv")
    t["zero"] = t["rows"] - t["traded"]
    t.groupby(t.index.year)[["rows", "zero"]].sum().to_csv(OUT / "zero_by_year.csv")
    print("moves", len(m), "symbols", m["symbol"].nunique(), "| ohlc rows", len(o),
          "| zero-volume bars", int(s["zero_volume_bars"].sum()), "| weekly not Monday", int(weeks.sum().iloc[0]))


if __name__ == "__main__":
    main()
