"""Load bars and pick qualifying days. Nothing here reads a bar after the day tested."""

import io

import pandas as pd
from psycopg2 import sql

from config.db_config import INDIA_EQUITY, asset_tables
from database.query import read_cursor

START = "2021-01-01"
MIN_CLOSE = 100
AVERAGE_BARS = 20
BREAK_MOVE = 0.35  # one-bar move that suggests an unadjusted split or bad price


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Daily price rows from START, and symbol names, in one read-only transaction."""
    tables = asset_tables(INDIA_EQUITY)
    price, symbol = (sql.Identifier(tables[k]) for k in ("price", "symbol"))

    def copy(cur, query):
        buffer = io.StringIO()
        cur.copy_expert(
            sql.SQL("COPY ({}) TO STDOUT WITH (FORMAT csv, HEADER)").format(query).as_string(cur),
            buffer,
        )
        buffer.seek(0)
        return pd.read_csv(buffer)

    with read_cursor() as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        cur.execute("SET LOCAL statement_timeout = 0")
        symbols = copy(cur, sql.SQL("SELECT symbol_id, symbol FROM {}").format(symbol))
        prices = copy(cur, sql.SQL(
            "SELECT symbol_id, date, open, high, low, close, volume, ttl_trd_qnty, "
            "turnover_lacs, deliv_per FROM {} WHERE timeframe = '1d' AND date >= {}"
        ).format(price, sql.Literal(START)))
    prices["date"] = pd.to_datetime(prices["date"])
    return prices, symbols


def market_sessions(prices: pd.DataFrame) -> pd.DatetimeIndex:
    """Dates on which at least half the usual number of stocks traded (past data only)."""
    traded = prices[(prices["volume"] > 0) & (prices["close"] > 0)]
    counts = traded.groupby("date").size().sort_index()
    return pd.DatetimeIndex(counts[counts >= 0.5 * counts.rolling(60, min_periods=1).median()].index)


def prepare(prices: pd.DataFrame, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """Keep traded bars on market sessions and mark the qualifying days.

    The 20-day average covers the stock's 20 traded bars before the day itself.
    """
    if prices.duplicated(["symbol_id", "date"]).any():
        raise ValueError("Duplicate (symbol_id, date) rows in the price data")
    bars = prices[(prices["close"] > 0) & (prices["volume"] > 0) & prices["date"].isin(sessions)]
    bars = bars.sort_values(["symbol_id", "date"]).reset_index(drop=True)
    bars["session"] = sessions.get_indexer(bars["date"])

    ids = bars["symbol_id"]

    def previous_mean(column: pd.Series) -> pd.Series:
        rolled = column.groupby(ids).rolling(AVERAGE_BARS, min_periods=AVERAGE_BARS).mean()
        return rolled.reset_index(level=0, drop=True).groupby(ids).shift()

    quantity = bars["ttl_trd_qnty"].where(bars["ttl_trd_qnty"] > 0)
    bars["avg_qnty"] = previous_mean(quantity)
    bars["avg_turnover"] = previous_mean(bars["turnover_lacs"])

    move = bars["close"] / bars.groupby(ids)["close"].shift() - 1
    bars["price_break"] = move.abs() > BREAK_MOVE

    # NSE quantities are not split-adjusted, Yahoo volume is. A jump in their ratio
    # means a split or bonus inside the averaging window.
    ratio = (quantity / bars["volume"]).groupby(ids).rolling(AVERAGE_BARS + 1, min_periods=2)
    spread = ratio.max().reset_index(level=0, drop=True) / ratio.min().reset_index(level=0, drop=True)
    bars["split_suspect"] = spread > 1.8

    bars["high_volume"] = (bars["close"] > MIN_CLOSE) & (bars["ttl_trd_qnty"] > bars["avg_qnty"])
    bars["qualifying"] = bars["high_volume"] & bars["deliv_per"].between(0, 100, inclusive="right")
    return bars


def add_conditions(bars: pd.DataFrame) -> pd.DataFrame:
    """Stock trend and market breadth, using closes up to and including each day.

    stock_up: close above the stock's own 50 and 200 bar averages.
    market_up: more than half of all traded stocks above their own 50 bar average.
    """
    ids = bars["symbol_id"]

    def average(window: int) -> pd.Series:
        rolled = bars["close"].groupby(ids).rolling(window, min_periods=window).mean()
        return rolled.reset_index(level=0, drop=True)

    sma_50, sma_200 = average(50), average(200)
    bars["has_history"] = sma_200.notna()
    bars["stock_up"] = (bars["close"] > sma_50) & (bars["close"] > sma_200)
    above = (bars["close"] > sma_50).astype(float).where(sma_50.notna())
    bars["market_up"] = above.groupby(bars["date"]).transform("mean") > 0.5
    return bars
