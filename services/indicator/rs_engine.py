"""Relative strength against a benchmark index."""

from collections.abc import Callable

import numpy as np
import pandas as pd

from config.constants import FREQUENCIES
from config.db_config import asset_tables
from config.logger import log
from database.connection import get_db_connection_cm
from database.query import fetch_frame, fetch_one, upsert_frame

LOOKBACK = 123
RS_MA_LEN = 50
TREND_BARS = 3
RS_SLOPE_PERIOD = 5

BENCHMARK_NAME = "Nifty 50"

# Asset type -> asset type that holds its benchmark index.
INDEX_MAPPING = {
    "yahoo_india_equity": "yahoo_india_index",
    "nse_india_index": "yahoo_india_index",
    "yahoo_india_index": "nse_india_index",
}


def get_benchmark_id(symbol_table: str) -> int:
    """Return the Nifty 50 id, or the first Nifty index if it is absent."""
    row = fetch_one(
        f"""
        SELECT symbol_id
        FROM {symbol_table}
        WHERE name ILIKE '%%Nifty%%'
        ORDER BY (LOWER(TRIM(name)) = LOWER(%s)) DESC, symbol_id
        LIMIT 1
        """,
        (BENCHMARK_NAME,),
    )
    if row is None:
        raise RuntimeError(f"No Nifty benchmark found in {symbol_table}")
    return int(row["symbol_id"])


# ==========================================================================
# VECTOR RISING / FALLING
# ==========================================================================

def calculate_trend_flags(df):

    grouped = df.groupby(
        "symbol_id",
        sort=False,
        observed=True
    )["rs_ma"]

    prev_1 = grouped.shift(1)
    prev_2 = grouped.shift(2)
    prev_3 = grouped.shift(3)

    # Exact equivalent of the existing ta.rising(..., 3)
    df["rs_ma_rising"] = (
        (df["rs_ma"] > prev_1) &
        (prev_1 > prev_2) &
        (prev_2 > prev_3)
    )

    # Exact equivalent of the existing ta.falling(..., 3)
    df["rs_ma_falling"] = (
        (df["rs_ma"] < prev_1) &
        (prev_1 < prev_2) &
        (prev_2 < prev_3)
    )

    return df


# ==========================================================================
# VECTORIZED RS ENGINE
# ==========================================================================

def calculate_all_symbols(stock_df, index_df):

    if stock_df.empty or index_df.empty:
        return pd.DataFrame()

    # ----------------------------------------------------------------------
    # 1. CLEAN STOCK DATA
    # ----------------------------------------------------------------------

    stock_df = stock_df.sort_values(
        ["symbol_id", "date"],
        kind="mergesort"
    )

    stock_df = stock_df.drop_duplicates(
        subset=["symbol_id", "date"],
        keep="first"
    )

    # ----------------------------------------------------------------------
    # 2. CLEAN INDEX DATA
    # ----------------------------------------------------------------------

    index_df = index_df.sort_values(
        "date",
        kind="mergesort"
    )

    index_df = index_df.drop_duplicates(
        subset=["date"],
        keep="first"
    )

    # ----------------------------------------------------------------------
    # 3. SINGLE GLOBAL INNER JOIN
    # ----------------------------------------------------------------------

    merged = stock_df.merge(
        index_df,
        on="date",
        how="inner",
        sort=False
    )

    if merged.empty:
        return pd.DataFrame()

    # ----------------------------------------------------------------------
    # 4. REMOVE INVALID PRICES
    # ----------------------------------------------------------------------

    merged = merged.dropna(
        subset=[
            "stock_close",
            "index_close"
        ]
    )

    if merged.empty:
        return pd.DataFrame()

    # Ensure continuous integer index for rolling calculations
    merged = merged.reset_index(drop=True)

    # ----------------------------------------------------------------------
    # 5. PRESERVE EXISTING MINIMUM HISTORY REQUIREMENT
    # ----------------------------------------------------------------------

    min_bars_needed = (
        LOOKBACK +
        RS_MA_LEN +
        TREND_BARS +
        RS_SLOPE_PERIOD
    )

    symbol_counts = merged.groupby(
        "symbol_id",
        sort=False,
        observed=True
    ).size()

    valid_symbols = symbol_counts[
        symbol_counts >= min_bars_needed
    ].index

    merged = merged[
        merged["symbol_id"].isin(valid_symbols)
    ].copy()

    if merged.empty:
        return pd.DataFrame()

    merged = merged.reset_index(drop=True)

    # ----------------------------------------------------------------------
    # 6. VECTORIZED RS
    #
    # RS = (Stock / Stock[123]) /
    #      (Index / Index[123]) - 1
    # ----------------------------------------------------------------------

    grouped = merged.groupby(
        "symbol_id",
        sort=False,
        observed=True
    )

    stock_prev = grouped["stock_close"].shift(LOOKBACK)
    index_prev = grouped["index_close"].shift(LOOKBACK)

    merged["rs"] = (
        (merged["stock_close"] / stock_prev) /
        (merged["index_close"] / index_prev)
    ) - 1

    # ----------------------------------------------------------------------
    # 7. VECTORIZED RS MOVING AVERAGE
    #
    # Pine: ta.sma(res, 50)
    # ----------------------------------------------------------------------

    rs_rolling = (
        merged.groupby(
            "symbol_id",
            sort=False,
            observed=True
        )["rs"]
        .rolling(
            window=RS_MA_LEN,
            min_periods=RS_MA_LEN
        )
        .mean()
    )

    merged["rs_ma"] = (
        rs_rolling
        .reset_index(level=0, drop=True)
    )

    # ----------------------------------------------------------------------
    # 8. VECTORIZED RS SLOPE
    #
    # Pine:
    # atan((rs - rs[5]) / 5)
    # ----------------------------------------------------------------------

    rs_prev = (
        merged.groupby(
            "symbol_id",
            sort=False,
            observed=True
        )["rs"]
        .shift(RS_SLOPE_PERIOD)
    )

    merged["rs_slope"] = np.arctan(
        (merged["rs"] - rs_prev) /
        RS_SLOPE_PERIOD
    )

    # ----------------------------------------------------------------------
    # 9. RISING / FALLING FLAGS
    # ----------------------------------------------------------------------

    merged = calculate_trend_flags(merged)

    # ----------------------------------------------------------------------
    # 10. REMOVE EARLY NAN / INVALID REGION
    # ----------------------------------------------------------------------

    merged = merged.replace(
        [np.inf, -np.inf],
        np.nan
    )

    merged = merged.dropna(
        subset=[
            "rs",
            "rs_ma",
            "rs_slope"
        ]
    )

    if merged.empty:
        return pd.DataFrame()

    # ----------------------------------------------------------------------
    # 11. FINAL OUTPUT
    # ----------------------------------------------------------------------

    return merged[[
        "symbol_id",
        "date",
        "rs",
        "rs_ma",
        "rs_slope",
        "rs_ma_rising",
        "rs_ma_falling"
    ]].copy()


# ==========================================================================
# MAIN ENGINE
# ==========================================================================

RS_VALUES = ["rs", "rs_ma", "rs_slope"]


def _refresh_timeframe(tables, benchmark_table, benchmark_id, timeframe, report) -> int:
    report("Computing RS", 0, 1)
    params = {"timeframe": timeframe, "benchmark": benchmark_id}
    stocks = fetch_frame(
        f"""
        SELECT symbol_id, date, COALESCE(adj_close, close) AS stock_close
        FROM {tables["price"]}
        WHERE timeframe = %(timeframe)s
        ORDER BY symbol_id, date
        """,
        params,
    )
    benchmark = fetch_frame(
        f"""
        SELECT date, COALESCE(adj_close, close) AS index_close
        FROM {benchmark_table}
        WHERE symbol_id = %(benchmark)s AND timeframe = %(timeframe)s
        ORDER BY date
        """,
        params,
    )
    result = calculate_all_symbols(stocks, benchmark)
    report("Computing RS", 1, 1)
    if result.empty:
        log(f"Not enough history for relative strength [{timeframe}]", "warning")
        return 0

    # Adding 0.0 turns the -0.0 that rounding can produce into 0.0.
    result[RS_VALUES] = result[RS_VALUES].round(2) + 0.0
    result["timeframe"] = timeframe
    report("Saving RS", 0, 1)
    with get_db_connection_cm() as conn:
        changed = upsert_frame(
            conn, tables["indicator"], result, ["symbol_id", "timeframe", "date"]
        )
    report("Saving RS", 1, 1)
    log(
        f"Relative strength saved [{timeframe}] | rows={len(result)} | "
        f"symbols={result['symbol_id'].nunique()} | changed={changed}"
    )
    return changed


def run_rs_engine(
    asset_type: str,
    progress_callback: Callable[[str, str, int, int], None] | None = None,
) -> int:
    """Recalculate relative strength for every timeframe. Returns rows changed.

    A failing timeframe does not stop the others, but it is reported at the
    end so a partial refresh is never shown as a success.
    """
    if asset_type not in INDEX_MAPPING:
        raise ValueError(f"No benchmark index is mapped for {asset_type}")
    tables = asset_tables(asset_type)
    benchmark = asset_tables(INDEX_MAPPING[asset_type])
    benchmark_id = get_benchmark_id(benchmark["symbol"])

    changed = 0
    failed: list[str] = []
    for timeframe in FREQUENCIES:

        def report(phase: str, done: int, total: int, timeframe=timeframe) -> None:
            if progress_callback:
                progress_callback(timeframe, phase, done, total)

        try:
            changed += _refresh_timeframe(
                tables, benchmark["price"], benchmark_id, timeframe, report
            )
        except Exception as exc:
            log(f"Relative strength failed [{timeframe}]: {exc}", "error")
            failed.append(f"{timeframe} ({exc})")
    if failed:
        raise RuntimeError(f"Relative strength failed for: {', '.join(failed)}")
    return changed
