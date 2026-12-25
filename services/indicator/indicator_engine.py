"""Technical indicators: calculation and bulk refresh."""

from collections.abc import Callable, Iterator

import numpy as np
import pandas as pd
import talib

from config.constants import FREQUENCIES
from config.db_config import ASSET_KEYS, asset_tables, stored_decimals
from config.logger import log
from database.connection import get_db_connection_cm
from database.query import fetch_frame, fetch_rows, upsert_frame
from services.common.validation_service import validate_dataframe_columns

SYMBOL_BATCH_SIZE = 50
PRICE_INPUTS = ["date", "open", "high", "low", "close", "adj_close", "volume"]


# =========================================================
# CALCULATE INDICATORS
# =========================================================

def calculate_indicators(df: pd.DataFrame, decimals: int = 2) -> pd.DataFrame:
    """Compute every engine-owned indicator for one symbol and timeframe.

    Uses raw close. Warm-up bars are stored as 0, matching the column defaults.
    Relative strength is owned by `rs_engine` and is not touched here.
    """

    validate_dataframe_columns(
        df,
        PRICE_INPUTS,
        context="Calculate indicators",
    )

    if not df["date"].is_monotonic_increasing:
        df = df.sort_values("date")

    df = df.reset_index(drop=True)

    # -----------------------------------------------------
    # PRICE DATA
    # -----------------------------------------------------

    price = df["close"].to_numpy(dtype=np.float64)
    volume = df["volume"].to_numpy(dtype=np.float64)

    # -----------------------------------------------------
    # OUTPUT DATAFRAME
    # -----------------------------------------------------

    out = pd.DataFrame(index=df.index)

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
    # 5. OBV
    # =====================================================

    obv = talib.OBV(price, volume)

    out["obv"] = obv

    out["obv_sma_13"] = talib.SMA(
        obv,
        timeperiod=13
    )

    out["obv_sma_21"] = talib.SMA(
        obv,
        timeperiod=21
    )

    # =====================================================
    # FINAL CLEANUP
    # =====================================================

    out = out.replace([np.inf, -np.inf], np.nan).round(decimals).fillna(0)
    out.insert(0, "date", df["date"])
    return out


# =========================================================
# REFRESH INDICATORS
# =========================================================

def _batches(items: list[int], size: int) -> Iterator[list[int]]:
    for start in range(0, len(items), size):
        yield items[start:start + size]


def _calculate_batch(prices: pd.DataFrame, timeframe: str, decimals: int) -> pd.DataFrame:
    """Calculate indicators for a price frame holding several symbols."""
    results = [
        calculate_indicators(rows.drop(columns="symbol_id"), decimals).assign(symbol_id=symbol_id)
        for symbol_id, rows in prices.groupby("symbol_id", sort=False)
    ]
    return pd.concat(results, ignore_index=True).assign(timeframe=timeframe)


def refresh_indicators(
    asset_types: list[str] | None = None,
    progress_callback: Callable[[str, int, int], None] | None = None,
) -> int:
    """Recalculate and store indicators. Returns rows inserted or changed.

    The full history is recalculated because EMA and RSI are recursive, but
    only rows whose values changed are written. Each batch commits on its own,
    so an interrupted refresh keeps completed work and can simply be rerun.
    """
    changed = 0
    for asset_key in asset_types or ASSET_KEYS:
        tables = asset_tables(asset_key)
        symbol_ids = [
            row["symbol_id"]
            for row in fetch_rows(
                f"SELECT symbol_id FROM {tables['symbol']} ORDER BY symbol_id"
            )
        ]
        log(f"Refreshing indicators | asset={asset_key} | symbols={len(symbol_ids)}")

        for timeframe in FREQUENCIES:
            done = 0
            if progress_callback:
                progress_callback(timeframe, done, len(symbol_ids))
            for batch in _batches(symbol_ids, SYMBOL_BATCH_SIZE):
                prices = fetch_frame(
                    f"""
                    SELECT symbol_id, {", ".join(PRICE_INPUTS)}
                    FROM {tables["price"]}
                    WHERE symbol_id = ANY(%(ids)s) AND timeframe = %(timeframe)s
                    ORDER BY symbol_id, date
                    """,
                    {"ids": batch, "timeframe": timeframe},
                )
                if not prices.empty:
                    indicators = _calculate_batch(prices, timeframe, stored_decimals(asset_key))
                    with get_db_connection_cm() as conn:
                        changed += upsert_frame(
                            conn,
                            tables["indicator"],
                            indicators,
                            ["symbol_id", "timeframe", "date"],
                        )
                done += len(batch)
                if progress_callback:
                    progress_callback(timeframe, done, len(symbol_ids))
    log(f"Indicators refreshed | changed={changed}")
    return changed
