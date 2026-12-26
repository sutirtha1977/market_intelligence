"""Run from the project root:  .venv/bin/python -m research.bollinger_volume_delivery

Reads the database in one read-only transaction and writes only to ./results.
"""

import io
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from psycopg2 import sql

from config.db_config import INDIA_EQUITY, asset_tables
from database.query import read_cursor

from .outcomes import HORIZONS, add_outcomes
from .report import (
    COST_PCT,
    breakdown,
    horizon_summary,
    markdown,
    overall_summary,
    verdict,
)
from .signals import exclusion_counts, market_calendar, prepare

RESULTS = Path(__file__).resolve().parent / "results"
IST = timezone(timedelta(hours=5, minutes=30))
FINAL_HOUR = 19  # before this hour IST, today's bar may still be incomplete


def _copy_frame(cur, query: sql.Composed) -> pd.DataFrame:
    buffer = io.StringIO()
    cur.copy_expert(
        sql.SQL("COPY ({}) TO STDOUT WITH (FORMAT csv, HEADER)").format(query).as_string(cur), buffer
    )
    buffer.seek(0)
    return pd.read_csv(buffer)


def load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    tables = asset_tables(INDIA_EQUITY)
    price, indicator, symbol = (sql.Identifier(tables[k]) for k in ("price", "indicator", "symbol"))
    with read_cursor() as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        cur.execute("SET LOCAL statement_timeout = 0")
        cur.execute(
            "SELECT table_name, column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = ANY(%s) "
            "ORDER BY table_name, ordinal_position",
            ([tables["price"], tables["indicator"], tables["symbol"]],),
        )
        schema = pd.DataFrame(cur.fetchall(), columns=["table", "column", "type"])
        symbols = _copy_frame(cur, sql.SQL("SELECT symbol_id, symbol FROM {}").format(symbol))
        prices = _copy_frame(cur, sql.SQL(
            "SELECT p.symbol_id, p.date, p.open, p.high, p.low, p.close, p.volume, p.deliv_per, "
            "p.deliv_qty, p.ttl_trd_qnty, i.bb_upper "
            "FROM {} p LEFT JOIN {} i ON i.symbol_id = p.symbol_id "
            "AND i.timeframe = p.timeframe AND i.date = p.date "
            "WHERE p.timeframe = '1d'"
        ).format(price, indicator))
    prices["date"] = pd.to_datetime(prices["date"])
    return prices, symbols, schema


def one_id_per_symbol(prices: pd.DataFrame, symbols: pd.DataFrame):
    """Keep one symbol_id (the longest history) for each ticker."""
    names = symbols.assign(symbol=symbols["symbol"].astype(str).str.strip().str.upper())
    names["rows"] = names["symbol_id"].map(prices.groupby("symbol_id").size()).fillna(0)
    names = names.sort_values(["rows", "symbol_id"], ascending=[False, True])
    kept = names.drop_duplicates("symbol")
    dropped = len(names) - len(kept)
    return prices[prices["symbol_id"].isin(kept["symbol_id"])], kept[["symbol_id", "symbol"]], dropped


def data_checks(prices: pd.DataFrame, bars: pd.DataFrame, extra: list) -> pd.DataFrame:
    ohlc_bad = (
        (prices["high"] < prices[["open", "close", "low"]].max(axis=1) - 0.01)
        | (prices["low"] > prices[["open", "close", "high"]].min(axis=1) + 0.01)
    )
    stored = bars[(bars["bb_upper"] > 0) & bars["bb_check"].notna()]
    stale = (stored["bb_upper"] - stored["bb_check"]).abs() > 0.02 + 1e-6 * stored["close"]
    traded = prices[(prices["ttl_trd_qnty"] > 0) & (prices["deliv_per"] > 0)]
    wrong_pct = (100 * traded["deliv_qty"] / traded["ttl_trd_qnty"] - traded["deliv_per"]).abs() > 0.05
    recomputed = bars["eligible"] & bars["c_volume"] & bars["c_delivery"] & (bars["close"] > bars["bb_check"])
    rows = extra + [
        ("Daily price rows", len(prices)),
        ("Stocks with daily prices", prices["symbol_id"].nunique()),
        ("First daily date", prices["date"].min().date()),
        ("Last daily date", prices["date"].max().date()),
        ("First date with delivery %", prices.loc[prices["deliv_per"] > 0, "date"].min().date()
         if (prices["deliv_per"] > 0).any() else "none"),
        ("Rows with close <= 0 or missing", int((~(prices["close"] > 0)).sum())),
        ("Rows with zero volume", int((prices["volume"] == 0).sum())),
        ("Rows with inconsistent OHLC", int(ohlc_bad.sum())),
        ("One-bar moves above 35%", int(bars["price_break"].sum())),
        ("Rows without a stored upper band (warm-up or not calculated)",
         int((~(bars["bb_upper"] > 0)).sum())),
        ("Stored band differs from one recomputed from close", int(stale.sum())),
        ("Signals if the band is recomputed instead of stored", int(recomputed.sum())),
        ("Delivery % differing from deliv_qty / ttl_trd_qnty", int(wrong_pct.sum())),
    ]
    return pd.DataFrame(rows, columns=["check", "value"])


def main() -> None:
    now = datetime.now(IST)
    print("Reading the database (read-only)...")
    prices, symbols, schema = load()
    if prices.empty:
        raise SystemExit("No daily India equity prices found.")

    last_final = now.date() if now.hour >= FINAL_HOUR else now.date() - timedelta(days=1)
    unfinished = int((prices["date"] > pd.Timestamp(last_final)).sum())
    prices = prices[prices["date"] <= pd.Timestamp(last_final)]
    prices, symbols, duplicates = one_id_per_symbol(prices, symbols)

    sessions, rejected = market_calendar(prices)
    print(f"Identifying signals in {len(prices):,} rows...")
    bars = prepare(prices, sessions)
    days = add_outcomes(bars, sessions).merge(symbols, on="symbol_id", validate="many_to_one")
    days["year"] = days["date"].dt.year.astype(str)
    signals = days[days["signal"]].sort_values(["date", "symbol"])
    if signals.duplicated(["symbol", "date"]).any():
        raise RuntimeError("Duplicate signals")
    if signals.empty:
        raise SystemExit("No signals found. Check that delivery data and indicators are loaded.")

    print(f"Measuring {len(signals):,} signals...")
    summary = horizon_summary(days, signals)
    overall = overall_summary(signals)
    exclusions = exclusion_counts(bars)
    checks = data_checks(prices, bars, [
        ("Run at (IST)", now.strftime("%Y-%m-%d %H:%M")),
        ("Rows dropped as possibly unfinished", unfinished),
        ("Duplicate tickers dropped", duplicates),
        ("Market sessions", len(sessions)),
        ("Dates rejected as non-sessions", len(rejected)),
    ])

    comparisons = []
    for label, mask in (
        ("All eligible stock-days", days["eligible"]),
        ("Band only", days["c_band"]),
        ("Band + volume", days["c_band"] & days["c_volume"]),
        ("Band + volume + delivery (signal)", days["signal"]),
    ):
        part = horizon_summary(days, days[mask])
        comparisons.append(part.assign(rule=label)[[
            "rule", "horizon", "measured", "higher_pct", "edge_points",
            "avg_return_pct", "excess_return_pct"]])
    comparisons = pd.concat(comparisons, ignore_index=True)

    clean = horizon_summary(days, signals[~signals["near_break"]])
    next_open = pd.DataFrame([{
        "horizon": f"T+{n}",
        "measured": int(signals[f"open_up_{n}"].count()),
        "higher_than_next_open_pct": 100 * signals[f"open_up_{n}"].mean(),
        "avg_return_pct": signals.loc[signals[f"open_up_{n}"].notna(), f"open_ret_{n}"].mean(),
    } for n in HORIZONS])

    by_year = breakdown(signals, "year")
    by_symbol = breakdown(signals, "symbol")

    RESULTS.mkdir(exist_ok=True)
    columns = ["symbol", "date", "close", "bb_upper", "volume", "prev_volume",
               "deliv_per", "prev_deliv_per", "next_open", "near_break"]
    for n in HORIZONS:
        columns += [f"status_{n}", f"close_t{n}", f"up_{n}", f"ret_{n}"]
    signals[columns].to_csv(RESULTS / "signals.csv", index=False, date_format="%Y-%m-%d")
    for name, table in (
        ("summary", summary), ("overall", overall), ("by_year", by_year),
        ("by_symbol", by_symbol), ("comparisons", comparisons), ("exclusions", exclusions),
        ("data_checks", checks), ("excluding_price_breaks", clean),
        ("next_open_entry", next_open), ("schema", schema),
    ):
        table.to_csv(RESULTS / f"{name}.csv", index=False)

    main_columns = ["horizon", "signals", "measured", "excluded_not_yet", "excluded_no_bar",
                    "higher", "higher_pct", "same_date_all_stocks_pct", "edge_points",
                    "edge_low", "edge_high"]
    return_columns = ["horizon", "avg_return_pct", "median_return_pct", "excess_return_pct",
                      "excess_return_low", "excess_return_high", "unchanged"]
    year_columns = ["year", "signals"] + [f"t{n}_higher_pct" for n in HORIZONS] + ["overall_higher_pct"]
    top = by_symbol.sort_values(["signals", "symbol"], ascending=[False, True]).head(25)
    symbol_columns = ["symbol", "signals"] + [f"t{n}_higher_pct" for n in HORIZONS] + ["overall_higher_pct"]
    report = f"""# Bollinger breakout + volume + delivery: results

Run {now:%d %b %Y %H:%M} IST. Signal dates: {signals['date'].min():%d %b %Y} to
{signals['date'].max():%d %b %Y}.
{len(signals):,} signals in {signals['symbol'].nunique():,} stocks. Method: `../METHODOLOGY.md`.

**Verdict (rule fixed before the run, costs {COST_PCT}%):** {verdict(summary)}

## Close higher than the Signal Day close

"edge" is the signal rate minus the rate for all eligible stocks on the same dates,
in percentage points, with its range.

{markdown(summary[main_columns])}

## Returns (%)

{markdown(summary[return_columns])}

## Overall

{markdown(overall)}

## Does each condition add anything?

{markdown(comparisons)}

## Year by year (% closing higher)

{markdown(by_year[year_columns])}

## Stocks with the most signals (% closing higher)

All stocks are in `by_symbol.csv`. Small counts say very little about one stock.

{markdown(top[symbol_columns])}

## Entry at the next session's open

Delivery % is published after the close, so the Signal Day close cannot normally be bought.

{markdown(next_open)}

## Without signals near a suspicious price jump

{markdown(clean[["horizon", "measured", "higher_pct", "edge_points", "excess_return_pct"]])}

## Exclusions

{markdown(exclusions)}

## Data checks

{markdown(checks)}

## Limits

Only stocks in the current symbol list are covered, so delisted companies are missing and
results are likely flattering. Costs, liquidity and price impact are not modelled beyond the
assumption above. No parameters were tuned, so there is no separate test period. This is a
description of past data, not a buy or sell recommendation.
"""
    (RESULTS / "REPORT.md").write_text(report, encoding="utf-8")
    print()
    print(summary[["horizon", "measured", "higher", "higher_pct",
                   "same_date_all_stocks_pct", "edge_points"]].round(2).to_string(index=False))
    print(f"\n{verdict(summary)}\nSaved to {RESULTS}")


if __name__ == "__main__":
    np.seterr(invalid="ignore")
    main()
