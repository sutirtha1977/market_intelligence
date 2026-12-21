# services/indicator/indicator_engine.py
import traceback
import warnings
from typing import Callable, List, Optional

import numpy as np
import pandas as pd
import talib

from psycopg2 import sql
from psycopg2.extras import execute_values

from tqdm import tqdm

from database.connection import (
    get_engine,
    get_db_connection_cm
)

from config.constants import FREQUENCIES
from config.db_config import ASSET_TABLE_CONFIG
from services.common.validation_service import validate_dataframe_columns
from config.logger import log


# =========================================================
# CONFIGURATION
# =========================================================

warnings.simplefilter(action="ignore", category=UserWarning)

SYMBOL_BATCH_SIZE = 50
INSERT_PAGE_SIZE = 1000

# Chandelier Exit settings - TradingView
CE_ATR_PERIOD = 10
CE_ATR_MULTIPLIER = 2.0
CE_USE_CLOSE = True


# =========================================================
# TRADINGVIEW ATR - WILDER RMA
# =========================================================

def calculate_tradingview_atr(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    length: int = 10
) -> np.ndarray:

    """
    Replicates TradingView ta.atr(length).

    True Range:
        Maximum of:
            High - Low
            abs(High - Previous Close)
            abs(Low - Previous Close)

    ATR:
        Wilder's RMA.

    Initial ATR:
        SMA of first 'length' True Range values.
    """

    high = np.asarray(high, dtype=np.float64)
    low = np.asarray(low, dtype=np.float64)
    close = np.asarray(close, dtype=np.float64)

    size = len(close)

    if not (len(high) == len(low) == size):
        raise ValueError(
            "High, low and close arrays must have equal lengths."
        )

    atr = np.full(size, np.nan, dtype=np.float64)

    if size < length:
        return atr

    # -----------------------------------------------------
    # TRUE RANGE
    # -----------------------------------------------------

    previous_close = np.empty(size, dtype=np.float64)

    previous_close[0] = np.nan
    previous_close[1:] = close[:-1]

    true_range = np.maximum.reduce([
        high - low,
        np.abs(high - previous_close),
        np.abs(low - previous_close)
    ])

    # TradingView ta.tr(true):
    # First candle uses High - Low.

    true_range[0] = high[0] - low[0]

    # -----------------------------------------------------
    # INITIAL ATR - SMA
    # -----------------------------------------------------

    initial_atr = np.mean(true_range[:length])

    atr[length - 1] = initial_atr

    # -----------------------------------------------------
    # WILDER'S RMA
    # -----------------------------------------------------

    for i in range(length, size):

        atr[i] = (
            atr[i - 1] * (length - 1)
            + true_range[i]
        ) / length

    return atr


# =========================================================
# CHANDELIER EXIT - TRADINGVIEW REPLICATION
# =========================================================

def calculate_chandelier_exit(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    length: int = CE_ATR_PERIOD,
    multiplier: float = CE_ATR_MULTIPLIER,
    use_close: bool = CE_USE_CLOSE
):
    """
    Replicates TradingView Chandelier Exit.

    Pine Script:
        atr = mult * ta.atr(length)

        longStop =
            (useClose ? ta.highest(close, length)
                      : ta.highest(high, length)) - atr

        shortStop =
            (useClose ? ta.lowest(close, length)
                      : ta.lowest(low, length)) + atr

    Recursive trailing stops and direction follow
    the original TradingView implementation.

    Returns:
        atr
        ce_long_stop
        ce_short_stop
        ce_direction
        ce_buy_signal
        ce_sell_signal
    """

    high = np.asarray(high, dtype=np.float64)
    low = np.asarray(low, dtype=np.float64)
    close = np.asarray(close, dtype=np.float64)

    size = len(close)

    if not (len(high) == len(low) == size):
        raise ValueError(
            "High, low and close arrays must have equal lengths."
        )

    # -----------------------------------------------------
    # 1. TRADINGVIEW ATR
    # -----------------------------------------------------

    atr = calculate_tradingview_atr(
        high=high,
        low=low,
        close=close,
        length=length
    )

    atr_multiplier = multiplier * atr

    # -----------------------------------------------------
    # 2. HIGHEST / LOWEST EXTREMUM
    # -----------------------------------------------------

    if use_close:

        highest_source = close
        lowest_source = close

    else:

        highest_source = high
        lowest_source = low

    highest = (
        pd.Series(highest_source)
        .rolling(
            window=length,
            min_periods=length
        )
        .max()
        .to_numpy(dtype=np.float64)
    )

    lowest = (
        pd.Series(lowest_source)
        .rolling(
            window=length,
            min_periods=length
        )
        .min()
        .to_numpy(dtype=np.float64)
    )

    # -----------------------------------------------------
    # 3. INITIAL STOPS
    # -----------------------------------------------------

    long_stop_raw = highest - atr_multiplier
    short_stop_raw = lowest + atr_multiplier

    long_stop = np.full(size, np.nan, dtype=np.float64)
    short_stop = np.full(size, np.nan, dtype=np.float64)

    # Pine Script:
    # var int dir = 1

    direction = np.ones(size, dtype=np.int8)

    buy_signal = np.zeros(size, dtype=bool)
    sell_signal = np.zeros(size, dtype=bool)

    # -----------------------------------------------------
    # 4. RECURSIVE TRAILING STOPS
    # -----------------------------------------------------

    for i in range(size):

        current_long = long_stop_raw[i]
        current_short = short_stop_raw[i]

        # No stop calculation until both values are valid.

        if not (
            np.isfinite(current_long)
            and np.isfinite(current_short)
            and np.isfinite(close[i])
        ):

            if i > 0:
                direction[i] = direction[i - 1]

            continue

        # -------------------------------------------------
        # PREVIOUS STOPS
        # -------------------------------------------------

        # Pine:
        # longStopPrev = nz(longStop[1], longStop)

        if i == 0 or not np.isfinite(long_stop[i - 1]):
            long_prev = current_long
        else:
            long_prev = long_stop[i - 1]

        # Pine:
        # shortStopPrev = nz(shortStop[1], shortStop)

        if i == 0 or not np.isfinite(short_stop[i - 1]):
            short_prev = current_short
        else:
            short_prev = short_stop[i - 1]

        # -------------------------------------------------
        # LONG STOP TRAILING
        # -------------------------------------------------

        # Pine:
        # longStop :=
        #     close[1] > longStopPrev
        #     ? max(longStop, longStopPrev)
        #     : longStop

        if i > 0 and close[i - 1] > long_prev:

            current_long = max(
                current_long,
                long_prev
            )

        # -------------------------------------------------
        # SHORT STOP TRAILING
        # -------------------------------------------------

        # Pine:
        # shortStop :=
        #     close[1] < shortStopPrev
        #     ? min(shortStop, shortStopPrev)
        #     : shortStop

        if i > 0 and close[i - 1] < short_prev:

            current_short = min(
                current_short,
                short_prev
            )

        long_stop[i] = current_long
        short_stop[i] = current_short

        # -------------------------------------------------
        # DIRECTION
        # -------------------------------------------------

        previous_direction = (
            direction[i - 1] if i > 0 else 1
        )

        # Pine:
        # dir := close > shortStopPrev ? 1 :
        #        close < longStopPrev ? -1 : dir

        if close[i] > short_prev:

            direction[i] = 1

        elif close[i] < long_prev:

            direction[i] = -1

        else:

            direction[i] = previous_direction

        # -------------------------------------------------
        # BUY / SELL SIGNALS
        # -------------------------------------------------

        # Pine:
        # buySignal = dir == 1 and dir[1] == -1

        buy_signal[i] = (
            direction[i] == 1
            and previous_direction == -1
        )

        # Pine:
        # sellSignal = dir == -1 and dir[1] == 1

        sell_signal[i] = (
            direction[i] == -1
            and previous_direction == 1
        )

    return (
        atr,
        long_stop,
        short_stop,
        direction,
        buy_signal,
        sell_signal
    )


# =========================================================
# CALCULATE INDICATORS
# =========================================================

def calculate_indicators(
    df: pd.DataFrame,
    asset_id: Optional[int] = None,
    timeframe: Optional[str] = None
) -> pd.DataFrame:

    validate_dataframe_columns(
        df,
        [
            "date",
            "open",
            "high",
            "low",
            "close",
            "adj_close",
            "volume"
        ],
        context="Calculate indicators",
    )

    if df.empty:
        return pd.DataFrame()

    if not df["date"].is_monotonic_increasing:
        df = df.sort_values("date")

    df = df.reset_index(drop=True)

    # -----------------------------------------------------
    # PRICE DATA
    # -----------------------------------------------------

    close_raw = df["close"].to_numpy(dtype=np.float64)
    adj_close = df["adj_close"].to_numpy(dtype=np.float64)

    price = np.where(
        np.isfinite(adj_close) & (adj_close > 0),
        adj_close,
        close_raw
    ).astype(np.float64)

    adjustment_factor = np.ones(len(df), dtype=np.float64)

    valid_adjustment = (
        np.isfinite(adj_close)
        & np.isfinite(close_raw)
        & (adj_close > 0)
        & (close_raw > 0)
    )

    adjustment_factor[valid_adjustment] = (
        adj_close[valid_adjustment] / close_raw[valid_adjustment]
    )

    high = (
        df["high"].to_numpy(dtype=np.float64)
        * adjustment_factor
    )

    low = (
        df["low"].to_numpy(dtype=np.float64)
        * adjustment_factor
    )

    volume = df["volume"].to_numpy(dtype=np.float64)

    # -----------------------------------------------------
    # OUTPUT DATAFRAME
    # -----------------------------------------------------

    out = pd.DataFrame(index=df.index)

    out["date"] = df["date"]

    # =====================================================
    # 1. EMA
    # =====================================================

    out["ema_3"] = talib.EMA(price, timeperiod=3)
    out["ema_5"] = talib.EMA(price, timeperiod=5)
    out["ema_7"] = talib.EMA(price, timeperiod=7)
    out["ema_9"] = talib.EMA(price, timeperiod=9)
    out["ema_10"] = talib.EMA(price, timeperiod=10)

    # =====================================================
    # 2. SMA
    # =====================================================

    out["sma_20"] = talib.SMA(price, timeperiod=20)
    out["sma_50"] = talib.SMA(price, timeperiod=50)
    out["sma_100"] = talib.SMA(price, timeperiod=100)
    out["sma_200"] = talib.SMA(price, timeperiod=200)

    out["sma_10_vol"] = talib.SMA(volume, timeperiod=10)
    out["sma_20_vol"] = talib.SMA(volume, timeperiod=20)

    # =====================================================
    # 3. RSI
    # =====================================================

    out["rsi_3"] = talib.RSI(price, timeperiod=3)
    out["rsi_9"] = talib.RSI(price, timeperiod=9)
    out["rsi_14"] = talib.RSI(price, timeperiod=14)

    ema_21_price = talib.EMA(price, timeperiod=21)

    out["rsi_10_ema_21"] = talib.RSI(
        ema_21_price,
        timeperiod=10
    )

    rsi9 = out["rsi_9"].to_numpy(dtype=np.float64)

    out["ema_rsi_9_3"] = talib.EMA(
        rsi9,
        timeperiod=3
    )

    out["ema_rsi_9_5"] = talib.EMA(
        rsi9,
        timeperiod=5
    )

    out["wma_rsi_9_21"] = talib.WMA(
        rsi9,
        timeperiod=21
    )

    # =====================================================
    # 4. BOLLINGER BANDS
    # =====================================================

    bb_u, bb_m, bb_l = talib.BBANDS(
        price,
        timeperiod=20,
        nbdevup=2,
        nbdevdn=2,
        matype=talib.MA_Type.SMA
    )

    out["bb_upper"] = bb_u
    out["bb_middle"] = bb_m
    out["bb_lower"] = bb_l

    # =====================================================
    # 5. CHANDELIER EXIT - TRADINGVIEW
    # =====================================================

    (
        ce_atr,
        ce_long_stop,
        ce_short_stop,
        ce_direction,
        ce_buy_signal,
        ce_sell_signal
    ) = calculate_chandelier_exit(
        high=high,
        low=low,
        close=price,
        length=CE_ATR_PERIOD,
        multiplier=CE_ATR_MULTIPLIER,
        use_close=CE_USE_CLOSE
    )

    # out["atr_10"] = ce_atr

    out["ce_long_stop"] = ce_long_stop
    out["ce_short_stop"] = ce_short_stop

    out["ce_direction"] = ce_direction

    out["ce_buy_signal"] = ce_buy_signal
    out["ce_sell_signal"] = ce_sell_signal

    # =====================================================
    # 6. OBV
    # =====================================================

    obv = talib.OBV(price, volume)

    out["obv"] = obv

    out["obv_sma_10"] = talib.SMA(
        obv,
        timeperiod=10
    )

    out["obv_sma_21"] = talib.SMA(
        obv,
        timeperiod=21
    )

    # =====================================================
    # FINAL CLEANUP
    # =====================================================

    return (
        out.replace([np.inf, -np.inf], np.nan)
        .round(2)
        .fillna(0)
    )


# =========================================================
# BUILD UPSERT SQL
# =========================================================

def build_upsert_sql(conn, indicator_table, columns):

    insert_columns = [
        "symbol_id",
        "timeframe",
        *columns
    ]

    column_sql = sql.SQL(", ").join(
        sql.Identifier(column)
        for column in insert_columns
    )

    update_columns = [
        column
        for column in insert_columns
        if column not in ("symbol_id", "timeframe", "date")
    ]

    update_sql = sql.SQL(", ").join(
        sql.SQL("{} = EXCLUDED.{}").format(
            sql.Identifier(column),
            sql.Identifier(column)
        )
        for column in update_columns
    )

    query = sql.SQL("""
        INSERT INTO {} ({})
        VALUES %s
        ON CONFLICT (symbol_id, timeframe, date)
        DO UPDATE SET {}
    """).format(
        sql.Identifier(indicator_table),
        column_sql,
        update_sql
    )

    return query.as_string(conn)


# =========================================================
# REFRESH INDICATORS
# =========================================================

def refresh_indicators(
    asset_types: Optional[List[str]] = None,
    progress_callback: Optional[Callable[[str, int, int], None]] = None,
) -> None:

    try:

        log("🛠 refresh_indicators started")

        asset_keys = asset_types or [
            key
            for key, tables in ASSET_TABLE_CONFIG.items()
            if all(
                column in tables
                for column in ("symbol", "price", "indicator")
            )
        ]

        engine = get_engine()

        # -------------------------------------------------
        # INDICATORS CALCULATED BY THIS ENGINE
        # -------------------------------------------------

        indicator_columns = [
            "date",

            "ema_3",
            "ema_5",
            "ema_7",
            "ema_9",
            "ema_10",

            "sma_20",
            "sma_50",
            "sma_100",
            "sma_200",

            "sma_10_vol",
            "sma_20_vol",

            "rsi_3",
            "rsi_9",
            "rsi_14",
            "rsi_10_ema_21",

            "ema_rsi_9_3",
            "ema_rsi_9_5",
            "wma_rsi_9_21",

            "bb_upper",
            "bb_middle",
            "bb_lower",

            # ATR / CHANDELIER EXIT
            # "atr_10",
            "ce_long_stop",
            "ce_short_stop",
            "ce_direction",
            "ce_buy_signal",
            "ce_sell_signal",

            # OBV
            "obv",
            "obv_sma_10",
            "obv_sma_21"
        ]

        with get_db_connection_cm() as write_conn:

            for asset_key in asset_keys:

                tables = ASSET_TABLE_CONFIG[asset_key]

                symbol_table = tables["symbol"]
                price_table = tables["price"]
                indicator_table = tables["indicator"]

                log(f"🔄 REFRESHING {indicator_table}")

                # IMPORTANT:
                # No TRUNCATE here.
                # RS is calculated independently.
                # Existing RS values must be preserved.

                asset_ids = pd.read_sql(
                    f"""
                    SELECT symbol_id
                    FROM {symbol_table}
                    ORDER BY symbol_id
                    """,
                    engine
                )["symbol_id"].tolist()

                total_assets = len(asset_ids)

                insert_sql = build_upsert_sql(
                    write_conn,
                    indicator_table,
                    indicator_columns
                )

                # -----------------------------------------
                # PROCESS EACH TIMEFRAME
                # -----------------------------------------

                for timeframe in FREQUENCIES:

                    log(
                        f"✅ UPDATING {indicator_table} "
                        f"| TIMEFRAME={timeframe}"
                    )

                    if progress_callback:
                        progress_callback(
                            timeframe,
                            0,
                            total_assets
                        )

                    terminal_progress = (
                        None
                        if progress_callback
                        else tqdm(
                            total=total_assets,
                            ncols=100,
                            desc=timeframe
                        )
                    )

                    completed_assets = 0

                    try:

                        for start in range(
                            0,
                            total_assets,
                            SYMBOL_BATCH_SIZE
                        ):

                            asset_batch = asset_ids[
                                start:start + SYMBOL_BATCH_SIZE
                            ]

                            placeholders = ",".join(
                                ["%s"] * len(asset_batch)
                            )

                            price_rows = pd.read_sql(
                                f"""
                                SELECT
                                    symbol_id,
                                    date,
                                    open,
                                    high,
                                    low,
                                    close,
                                    adj_close,
                                    volume
                                FROM {price_table}
                                WHERE symbol_id IN ({placeholders})
                                  AND timeframe = %s
                                ORDER BY symbol_id, date
                                """,
                                engine,
                                params=(
                                    *asset_batch,
                                    timeframe
                                ),
                            )

                            asset_data = {
                                symbol_id: rows.drop(
                                    columns="symbol_id"
                                ).reset_index(drop=True)

                                for symbol_id, rows in price_rows.groupby(
                                    "symbol_id",
                                    sort=False
                                )
                            }

                            # ---------------------------------
                            # PROCESS EACH SYMBOL
                            # ---------------------------------

                            for asset_id in asset_batch:

                                symbol_data = asset_data.get(asset_id)

                                if (
                                    symbol_data is not None
                                    and not symbol_data.empty
                                ):

                                    indicators = calculate_indicators(
                                        symbol_data,
                                        asset_id=asset_id,
                                        timeframe=timeframe
                                    )

                                    if not indicators.empty:

                                        rows = [
                                            (
                                                asset_id,
                                                timeframe,
                                                *values
                                            )
                                            for values in indicators[
                                                indicator_columns
                                            ].itertuples(
                                                index=False,
                                                name=None
                                            )
                                        ]

                                        with write_conn.cursor() as cur:

                                            execute_values(
                                                cur,
                                                insert_sql,
                                                rows,
                                                page_size=INSERT_PAGE_SIZE
                                            )

                                completed_assets += 1

                                if terminal_progress is not None:
                                    terminal_progress.update(1)

                                if progress_callback:
                                    progress_callback(
                                        timeframe,
                                        completed_assets,
                                        total_assets
                                    )

                    finally:

                        if terminal_progress is not None:
                            terminal_progress.close()

                write_conn.commit()

                log(f"✅ COMPLETED {indicator_table}")

        log("✅ INDICATORS REFRESH COMPLETED SUCCESSFULLY")

    except Exception:

        log(
            f"❌ REFRESH_INDICATORS FAILED\n"
            f"{traceback.format_exc()}"
        )

        raise
