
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
from services.equity.validation_service import validate_dataframe_columns
from config.logger import log

# =========================================================
# CONFIGURATION
# =========================================================

warnings.simplefilter(action="ignore", category=UserWarning)

SYMBOL_BATCH_SIZE = 50
INSERT_PAGE_SIZE = 1000


# =========================================================
# SUPERTREND
# =========================================================

def calculate_supertrend(high, low, close):

    function = getattr(talib, "SUPERTREND", None)

    if function is None:
        raise RuntimeError(
            "SUPERTREND function is not available in installed TA-Lib."
        )

    try:
        result = function(
            high,
            low,
            close,
            timeperiod=10,
            multiplier=3.0
        )

    except TypeError:
        try:
            result = function(
                high,
                low,
                close,
                period=10,
                multiplier=3.0
            )

        except TypeError as exc:
            raise RuntimeError(
                "Unable to call SUPERTREND. "
                "Check the installed extension's function signature."
            ) from exc

    if not isinstance(result, tuple) or len(result) != 2:
        raise RuntimeError(
            "SUPERTREND must return two arrays: "
            "(supertrend_line, supertrend_direction)."
        )

    supertrend, direction = result

    return (
        np.asarray(supertrend, dtype=np.float64),
        np.asarray(direction, dtype=np.float64)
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
    # 5. SUPERTREND
    # =====================================================

    supertrend, supertrend_direction = calculate_supertrend(
        high,
        low,
        price
    )

    out["supertrend"] = supertrend
    out["supertrend_direction"] = supertrend_direction

    # =====================================================
    # 6. ROC / ROCP
    # =====================================================

    out["roc_10"] = talib.ROC(
        price,
        timeperiod=10
    )

    out["roc_20"] = talib.ROC(
        price,
        timeperiod=20
    )

    out["rocp_10"] = talib.ROCP(
        price,
        timeperiod=10
    )

    # =====================================================
    # 7. WILLIAMS %R
    # =====================================================

    out["willr_14"] = talib.WILLR(
        high,
        low,
        price,
        timeperiod=14
    )

    # =====================================================
    # 8. MONEY FLOW INDEX
    # =====================================================

    out["mfi_14"] = talib.MFI(
        high,
        low,
        price,
        volume,
        timeperiod=14
    )

    # =====================================================
    # 9. ATR
    # =====================================================

    out["atr_14"] = talib.ATR(
        high,
        low,
        price,
        timeperiod=14
    )

    out["atr_22"] = talib.ATR(
        high,
        low,
        price,
        timeperiod=22
    )

    # =====================================================
    # 10. OBV
    # =====================================================

    obv = talib.OBV(price, volume)

    out["obv"] = obv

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
            "supertrend",
            "supertrend_direction",
            "roc_10",
            "roc_20",
            "rocp_10",
            "willr_14",
            "mfi_14",
            "atr_14",
            "atr_22",
            "obv",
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
                # RS and CE are calculated independently.
                # Truncating would delete their existing values.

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
