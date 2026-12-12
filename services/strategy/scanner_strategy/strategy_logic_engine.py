
import pandas as pd
import numpy as np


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

        "daily_low",
        "daily_min_low_5",
        "daily_min_low_10",

        "daily_close",
        "daily_sma_20",
        "daily_prev_close",
        "daily_prev_sma_20",

        "rsi_3",
        "rsi_9",
        "ema_rsi_9_3",
        "wma_rsi_9_21",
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
    # 5-DAY MINIMUM LOW = 10-DAY MINIMUM LOW
    # -----------------------------------------------------

    condition_1 = np.isclose(
        df["daily_min_low_5"],
        df["daily_min_low_10"],
        rtol=1e-9,
        atol=1e-8
    )

    # -----------------------------------------------------
    # CONDITION 2:
    # DAILY CLOSE > DAILY SMA 20
    # -----------------------------------------------------

    condition_2 = (
        df["daily_close"] > df["daily_sma_20"]
    )

    # -----------------------------------------------------
    # CONDITION 3:
    # PREVIOUS CLOSE <= PREVIOUS SMA 20
    # -----------------------------------------------------

    condition_3 = (
        df["daily_prev_close"] <=
        df["daily_prev_sma_20"]
    )

    # -----------------------------------------------------
    # CONDITION 4:
    # RSI 3 > RSI 9
    # -----------------------------------------------------

    condition_4 = (
        df["rsi_3"] > df["rsi_9"]
    )

    # -----------------------------------------------------
    # CONDITION 5:
    # RSI 9 > EMA(RSI 9, 3)
    # -----------------------------------------------------

    condition_5 = (
        df["rsi_9"] > df["ema_rsi_9_3"]
    )

    # -----------------------------------------------------
    # CONDITION 6:
    # EMA(RSI 9, 3) > WMA(RSI 9, 21)
    # -----------------------------------------------------

    condition_6 = (
        df["ema_rsi_9_3"] >
        df["wma_rsi_9_21"]
    )

    # -----------------------------------------------------
    # CONDITION 7:
    # WMA(RSI 9, 21) > 40
    # -----------------------------------------------------

    condition_7 = (
        df["wma_rsi_9_21"] > 40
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
    print("LOGIC ENGINE:", result.columns.tolist())
    print("INDEX COLUMN:", "associated_indices" in result.columns)
    return (
        result
        .sort_values(
            ["signal_date", "symbol"]
        )
        .reset_index(drop=True)
    )
