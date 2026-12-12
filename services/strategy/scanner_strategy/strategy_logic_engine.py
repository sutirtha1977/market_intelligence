
# services/scanners/your_scanner/scanner_logic_engine.py

import pandas as pd
import numpy as np


# --------------------------------------------------------------------------
def scanner_logic(
    df: pd.DataFrame,
    asset_type: str
) -> pd.DataFrame:

    if df is None or df.empty:
        return pd.DataFrame()

    df = df.copy()

    # -----------------------------------------------------
    # REQUIRED COLUMNS
    # -----------------------------------------------------

    required_columns = [
        "symbol_id",
        "symbol",
        "signal_date",

        "signal_low",
        "signal_min_low_5w",
        "signal_min_low_10w",

        "signal_close",
        "signal_sma_20",
        "previous_close",
        "previous_sma_20",

        "signal_rsi_3",
        "signal_rsi_9",
        "signal_ema_rsi_9_3",
        "signal_wma_rsi_9_21",
    ]

    missing = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing scanner columns: {missing}"
        )

    # -----------------------------------------------------
    # REMOVE ROWS WITH MISSING REQUIRED VALUES
    # -----------------------------------------------------

    df = df.dropna(
        subset=required_columns
    ).copy()

    if df.empty:
        return pd.DataFrame()

    # -----------------------------------------------------
    # CONDITION 1:
    # 5-WEEK MINIMUM LOW = 10-WEEK MINIMUM LOW
    # -----------------------------------------------------

    condition_1 = np.isclose(
        df["signal_min_low_5w"],
        df["signal_min_low_10w"],
        rtol=1e-9,
        atol=1e-8
    )

    # -----------------------------------------------------
    # CONDITION 2:
    # CURRENT WEEK CLOSE > WEEKLY SMA 20
    # -----------------------------------------------------

    condition_2 = (
        df["signal_close"] > df["signal_sma_20"]
    )

    # -----------------------------------------------------
    # CONDITION 3:
    # PREVIOUS WEEK CLOSE <= PREVIOUS WEEK SMA 20
    # -----------------------------------------------------

    condition_3 = (
        df["previous_close"] <=
        df["previous_sma_20"]
    )

    # -----------------------------------------------------
    # CONDITION 4:
    # RSI 3 > RSI 9
    # -----------------------------------------------------

    condition_4 = (
        df["signal_rsi_3"] > df["signal_rsi_9"]
    )

    # -----------------------------------------------------
    # CONDITION 5:
    # RSI 9 > EMA(RSI 9, 3)
    # -----------------------------------------------------

    condition_5 = (
        df["signal_rsi_9"] >
        df["signal_ema_rsi_9_3"]
    )

    # -----------------------------------------------------
    # CONDITION 6:
    # EMA(RSI 9, 3) > WMA(RSI 9, 21)
    # -----------------------------------------------------

    condition_6 = (
        df["signal_ema_rsi_9_3"] >
        df["signal_wma_rsi_9_21"]
    )

    # -----------------------------------------------------
    # CONDITION 7:
    # WMA(RSI 9, 21) > 40
    # -----------------------------------------------------

    condition_7 = (
        df["signal_wma_rsi_9_21"] > 40
    )

    # -----------------------------------------------------
    # FINAL SCANNER FILTER
    # -----------------------------------------------------

    final_filter = (
        condition_1 &
        condition_2 &
        condition_3 &
        condition_4 &
        condition_5 &
        condition_6 &
        condition_7
    )

    result = df.loc[final_filter].copy()

    if result.empty:
        return pd.DataFrame()

    return (
        result
        .sort_values(
            ["signal_date", "symbol"]
        )
        .reset_index(drop=True)
    )


# --------------------------------------------------------------------------
