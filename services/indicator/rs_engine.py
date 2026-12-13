#services/indicator/rs_engine.py
from typing import Callable, Optional

import numpy as np
import pandas as pd

from sqlalchemy import text

from database.connection import get_engine, get_db_connection_cm
from config.logger import log
from config.db_config import ASSET_TABLE_CONFIG
from config.constants import FREQUENCIES


# ==========================================================================
# CONFIGURATION
# ==========================================================================

LOOKBACK = 123
RS_MA_LEN = 50
TREND_BARS = 3
RS_SLOPE_PERIOD = 5

# Database write batch size
BATCH_SIZE = 10000

# Progress callback frequency
PROGRESS_UPDATES = 100


# ==========================================================================
# INDEX ID
# ==========================================================================

def get_index_id(engine, symbol_table):

    query = text(f"""
        SELECT symbol_id
        FROM {symbol_table}
        WHERE name ILIKE '%Nifty%'
        LIMIT 1
    """)

    with engine.connect() as conn:
        result = conn.execute(query).scalar()

    if result is None:
        raise Exception("Index not found")

    return int(result)


# ==========================================================================
# PINE RS CALCULATION
# ==========================================================================

def compute_rs_series(stock, index, length=LOOKBACK):

    return (
        (stock / stock.shift(length)) /
        (index / index.shift(length))
    ) - 1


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
# DATABASE BULK UPSERT
# ==========================================================================

def save_rs_results(
    final_df,
    indicators_table,
    timeframe,
    progress_callback=None
):

    if final_df.empty:
        return

    # ----------------------------------------------------------------------
    # CONVERT TO DATABASE PRECISION
    # ----------------------------------------------------------------------

    save_df = final_df.copy()

    save_df["rs"] = save_df["rs"].round(2)
    save_df["rs_ma"] = save_df["rs_ma"].round(2)
    save_df["rs_slope"] = save_df["rs_slope"].round(2)

    # ----------------------------------------------------------------------
    # PREPARE SQL
    # ----------------------------------------------------------------------

    upsert_query = f"""
        INSERT INTO {indicators_table} (
            symbol_id,
            timeframe,
            date,
            rs,
            rs_ma,
            rs_slope,
            rs_ma_rising,
            rs_ma_falling
        )
        VALUES (
            %s, %s, %s,
            %s, %s, %s,
            %s, %s
        )
        ON CONFLICT (
            symbol_id,
            timeframe,
            date
        )
        DO UPDATE SET

            rs = EXCLUDED.rs,
            rs_ma = EXCLUDED.rs_ma,
            rs_slope = EXCLUDED.rs_slope,

            rs_ma_rising =
                EXCLUDED.rs_ma_rising,

            rs_ma_falling =
                EXCLUDED.rs_ma_falling
    """

    # ----------------------------------------------------------------------
    # CONVERT DATAFRAME TO TUPLES
    # ----------------------------------------------------------------------

    data = [
        (
            int(row.symbol_id),
            timeframe,
            row.date,
            float(row.rs),
            float(row.rs_ma),
            float(row.rs_slope),
            bool(row.rs_ma_rising),
            bool(row.rs_ma_falling)
        )
        for row in save_df.itertuples(index=False)
    ]

    total_rows = len(data)

    total_batches = (
        total_rows + BATCH_SIZE - 1
    ) // BATCH_SIZE

    # ----------------------------------------------------------------------
    # BATCH UPSERT
    # ----------------------------------------------------------------------

    with get_db_connection_cm() as conn:

        cur = conn.cursor()

        try:

            if progress_callback:
                progress_callback(
                    timeframe,
                    "Saving RS",
                    0,
                    total_batches
                )

            for batch_number, start in enumerate(
                range(0, total_rows, BATCH_SIZE),
                start=1
            ):

                batch = data[
                    start:start + BATCH_SIZE
                ]

                cur.executemany(
                    upsert_query,
                    batch
                )

                if progress_callback:
                    progress_callback(
                        timeframe,
                        "Saving RS",
                        batch_number,
                        total_batches
                    )

            conn.commit()

        except Exception:
            conn.rollback()
            raise

        finally:
            cur.close()


# ==========================================================================
# MAIN ENGINE
# ==========================================================================

def run_rs_engine(
    asset_type,
    progress_callback: Optional[
        Callable[[str, str, int, int], None]
    ] = None
):

    engine = get_engine()

    cfg = ASSET_TABLE_CONFIG[asset_type]

    # ----------------------------------------------------------------------
    # INDEX MAPPING
    # ----------------------------------------------------------------------

    INDEX_MAPPING = {
        "yahoo_india_equity": "yahoo_india_index",
        "nse_india_index": "yahoo_india_index",
        "yahoo_india_index": "nse_india_index",
    }

    index_asset_type = INDEX_MAPPING.get(asset_type)

    if not index_asset_type:
        raise Exception(
            f"No index mapping defined for {asset_type}"
        )

    index_cfg = ASSET_TABLE_CONFIG[index_asset_type]

    PRICE = cfg["price"]
    INDICATORS = cfg["indicator"]
    INDEX_PRICE = index_cfg["price"]

    nifty_id = get_index_id(
        engine,
        index_cfg["symbol"]
    )

    # ----------------------------------------------------------------------
    # TIMEFRAME LOOP
    # ----------------------------------------------------------------------

    for timeframe in FREQUENCIES:

        log(
            f"Computing RS: "
            f"{asset_type} | {timeframe}"
        )

        try:

            # --------------------------------------------------------------
            # STOCK QUERY
            # --------------------------------------------------------------

            stock_query = text(f"""
                SELECT
                    symbol_id,
                    date,
                    COALESCE(adj_close, close) AS stock_close

                FROM {PRICE}

                WHERE timeframe = :timeframe

                ORDER BY symbol_id, date
            """)

            # --------------------------------------------------------------
            # INDEX QUERY
            # --------------------------------------------------------------

            index_query = text(f"""
                SELECT
                    date,
                    COALESCE(adj_close, close) AS index_close

                FROM {INDEX_PRICE}

                WHERE symbol_id = :nifty_id
                  AND timeframe = :timeframe

                ORDER BY date
            """)

            # --------------------------------------------------------------
            # FETCH DATA
            # --------------------------------------------------------------

            with engine.connect() as conn:

                stock_df = pd.read_sql(
                    stock_query,
                    conn,
                    params={
                        "timeframe": timeframe
                    }
                )

                index_df = pd.read_sql(
                    index_query,
                    conn,
                    params={
                        "nifty_id": nifty_id,
                        "timeframe": timeframe
                    }
                )

            total_symbols = (
                stock_df["symbol_id"].nunique()
                if not stock_df.empty
                else 0
            )

            if progress_callback:
                progress_callback(
                    timeframe,
                    "Computing RS",
                    0,
                    1
                )

            # --------------------------------------------------------------
            # VECTOR CALCULATIONS
            # --------------------------------------------------------------

            final_df = calculate_all_symbols(
                stock_df,
                index_df
            )

            if final_df.empty:

                log(
                    f"No RS generated: "
                    f"{asset_type} [{timeframe}]"
                )

                if progress_callback:
                    progress_callback(
                        timeframe,
                        "Computing RS",
                        1,
                        1
                    )

                continue

            # --------------------------------------------------------------
            # LOG RESULTS
            # --------------------------------------------------------------

            log(
                f"RS rows: "
                f"{asset_type} [{timeframe}] "
                f"= {len(final_df)}"
            )

            log(
                f"RS symbols processed: "
                f"{asset_type} [{timeframe}] "
                f"= {final_df['symbol_id'].nunique()} "
                f"/ {total_symbols}"
            )

            # --------------------------------------------------------------
            # DATABASE UPSERT
            # --------------------------------------------------------------

            save_rs_results(
                final_df=final_df,
                indicators_table=INDICATORS,
                timeframe=timeframe,
                progress_callback=progress_callback
            )

            if progress_callback:
                progress_callback(
                    timeframe,
                    "Computing RS",
                    1,
                    1
                )

            log(
                f"RS completed: "
                f"{asset_type} [{timeframe}]"
            )

        except Exception as e:

            log(
                f"RS FAILED: "
                f"{asset_type} [{timeframe}] : {e}"
            )

            # Preserve existing behavior:
            # continue processing subsequent timeframes.
            continue
