"""Load prices into date x symbol arrays."""

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from config.db_config import asset_tables
from database.query import fetch_frame
from research.volume_price_contraction.config import ResearchConfig
from services.indicator.rs_engine import get_benchmark_id
from services.market.session_service import CLOSE, IST

FIELDS = ("open", "high", "low", "close", "volume", "rs", "rs_ma")
MIN_DATE_BREADTH = 0.2  # drop dates on which almost nothing traded


@dataclass(frozen=True)
class Panel:
    """Aligned arrays of shape (dates, symbols). Untraded bars are NaN."""

    timeframe: str
    dates: pd.DatetimeIndex
    symbol_ids: np.ndarray
    symbols: np.ndarray
    names: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray
    raw_close: np.ndarray
    rs: np.ndarray
    rs_ma: np.ndarray
    benchmark: np.ndarray  # shape (dates,)

    def until(self, last: pd.Timestamp) -> "Panel":
        """The panel as it stood at `last`."""
        keep = self.dates <= last
        cut = {
            name: value[keep]
            for name, value in self.__dict__.items()
            if isinstance(value, np.ndarray) and value.shape[0] == len(self.dates)
            and name not in ("symbol_ids", "symbols", "names")
        }
        return Panel(**{**self.__dict__, **cut, "dates": self.dates[keep]})


def last_day(dates: pd.DatetimeIndex, timeframe: str) -> pd.DatetimeIndex:
    """Calendar day on which each bar is finished."""
    if timeframe == "1wk":
        return dates + pd.Timedelta(days=4)  # bars are stamped Monday
    if timeframe == "1mo":
        return dates + pd.offsets.MonthEnd(0)
    return dates


def completed(dates: pd.DatetimeIndex, timeframe: str, now: datetime) -> np.ndarray:
    """Which bars are closed at `now` (IST)."""
    today = pd.Timestamp(now.date())
    settled = today if now.time() > CLOSE else today - timedelta(days=1)
    return np.asarray(last_day(dates, timeframe) <= settled)


def build_panel(
    prices: pd.DataFrame, benchmark: pd.DataFrame, timeframe: str
) -> Panel:
    """Pivot long price rows to arrays, adjusting for splits and dividends.

    A bar with no volume, or with inconsistent OHLC, counts as untraded: a
    halted stock must not look like an extreme contraction.
    """
    prices = prices.copy()
    prices["date"] = pd.to_datetime(prices["date"])
    numeric = ["open", "high", "low", "close", "adj_close", "volume", "rs", "rs_ma"]
    prices[numeric] = prices[numeric].apply(pd.to_numeric, errors="coerce").astype(float)
    ohlc = prices[["open", "high", "low", "close"]]
    traded = (
        (prices["volume"] > 0) & (ohlc > 0).all(axis=1)
        & (prices["high"] >= ohlc.max(axis=1)) & (prices["low"] <= ohlc.min(axis=1))
    )
    prices = prices[traded].drop_duplicates(["date", "symbol_id"], keep="last")
    if prices.empty:
        raise ValueError(f"No traded {timeframe} bars found")

    prices["raw_close"] = prices["close"]
    factor = (prices["adj_close"].where(prices["adj_close"] > 0) / prices["close"]).fillna(1.0)
    for column in ("open", "high", "low", "close"):
        prices[column] = prices[column] * factor

    wide = {
        name: prices.pivot(index="date", columns="symbol_id", values=name)
        for name in (*FIELDS, "raw_close")
    }
    count = wide["close"].notna().sum(axis=1)
    dates = wide["close"].index[count >= MIN_DATE_BREADTH * count.median()]
    ids = wide["close"].columns
    labels = prices.drop_duplicates("symbol_id").set_index("symbol_id").loc[ids]
    index = benchmark.assign(date=pd.to_datetime(benchmark["date"])).drop_duplicates("date")
    return Panel(
        timeframe=timeframe,
        dates=pd.DatetimeIndex(dates),
        symbol_ids=ids.to_numpy(),
        symbols=labels["symbol"].to_numpy(),
        names=labels["name"].fillna("").to_numpy(),
        benchmark=index.set_index("date")["close"].astype(float).reindex(dates).ffill().to_numpy(),
        **{name: frame.loc[dates].to_numpy(float) for name, frame in wide.items()},
    )


def weekly_panel(daily: Panel, config: ResearchConfig, now: datetime) -> Panel:
    """Monday-to-Friday bars built from daily ones.

    Stored weekly bars cannot be used: Yahoo starts its weeks on the weekday
    of the requested start date, so stocks downloaded at different times have
    weeks that do not line up.
    """
    monday = daily.dates.to_period("W-SUN").start_time
    weeks = monday.unique()
    keep = weeks >= pd.Timestamp(config.start)  # the first week is cut by New Year
    if not config.include_incomplete:
        keep &= completed(weeks, "1wk", now)
    if not keep.any():
        raise ValueError(f"No completed 1wk prices stored for {config.year}")

    def group(x: np.ndarray, how: str) -> np.ndarray:
        frame = pd.DataFrame(x).groupby(np.asarray(monday))
        wide = frame.sum(min_count=1) if how == "sum" else getattr(frame, how)()
        return wide.to_numpy(float)[keep]

    blank = np.full((int(keep.sum()), len(daily.symbols)), np.nan)
    return Panel(
        timeframe="1wk", dates=pd.DatetimeIndex(weeks[keep]), symbol_ids=daily.symbol_ids,
        symbols=daily.symbols, names=daily.names,
        open=group(daily.open, "first"), high=group(daily.high, "max"),
        low=group(daily.low, "min"), close=group(daily.close, "last"),
        volume=group(daily.volume, "sum"), raw_close=group(daily.raw_close, "last"),
        rs=blank, rs_ma=blank, benchmark=group(daily.benchmark, "last")[:, 0],
    )


def load_panel(
    config: ResearchConfig, timeframe: str, as_of: datetime | None = None,
    daily: Panel | None = None,
) -> Panel:
    """Read one timeframe in a single query per table.

    With `as_of`, bars that were not finished at that moment are not read
    into the panel, so a historical screen sees exactly what was known then.
    Symbols since marked inactive are kept, to limit survivorship bias.
    Weekly bars come from daily ones; pass `daily` to avoid reading it again.
    """
    if timeframe == "1wk":
        daily = daily or load_panel(config, "1d", as_of)
        return weekly_panel(daily, config, as_of or datetime.now(IST))
    tables = asset_tables(config.asset_key)
    index_tables = asset_tables(config.benchmark_key)
    now = as_of or datetime.now(IST)
    params = {
        "timeframe": timeframe, "start": config.start,
        "end": min(config.end, now.date()),
        "benchmark": get_benchmark_id(index_tables["symbol"]),
    }
    prices = fetch_frame(
        f"""
        SELECT p.symbol_id, s.symbol, s.name, p.date, p.open, p.high, p.low, p.close,
               p.adj_close, p.volume, i.rs, i.rs_ma
        FROM {tables["price"]} p
        JOIN {tables["symbol"]} s ON s.symbol_id = p.symbol_id
        LEFT JOIN {tables["indicator"]} i
            ON i.symbol_id = p.symbol_id AND i.timeframe = p.timeframe AND i.date = p.date
        WHERE p.timeframe = %(timeframe)s
          AND p.date BETWEEN %(start)s AND %(end)s
        """,
        params,
    )
    benchmark = fetch_frame(
        f"""
        SELECT date, COALESCE(NULLIF(adj_close, 0), close) AS close
        FROM {index_tables["price"]}
        WHERE symbol_id = %(benchmark)s AND timeframe = %(timeframe)s
          AND date BETWEEN %(start)s AND %(end)s
        """,
        params,
    )
    if not config.include_incomplete and not prices.empty:
        dates = pd.DatetimeIndex(pd.to_datetime(prices["date"]))
        prices = prices[completed(dates, timeframe, now)]
    if prices.empty:
        raise ValueError(f"No completed {timeframe} prices stored for {config.year}")
    return build_panel(prices, benchmark, timeframe)
