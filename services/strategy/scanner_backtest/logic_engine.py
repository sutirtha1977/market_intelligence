
# services/strategy/scanner_backtest/logic_engine.py

import pandas as pd


def scanner_logic(
    df: pd.DataFrame,
    asset_type: str
) -> pd.DataFrame:

    if df is None or df.empty:
        return pd.DataFrame()

    # --------------------------------------------------
    # REQUIRED COLUMNS
    # --------------------------------------------------

    required_columns = [
        "signal_week_close",
        "sma_20",

        "daily_close",
        "daily_sma_20",
        "daily_prev_close",
        "daily_prev_sma_20",

        "rsi_3",
        "rsi_9",
        "ema_rsi_9_3",
        "wma_rsi_9_21",

        "rsi_10_ema_21",
        "rs",
    ]

    missing = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing scanner columns: {missing}"
        )

    # --------------------------------------------------
    # REMOVE INCOMPLETE INDICATOR DATA
    # --------------------------------------------------

    df = df.dropna(
        subset=required_columns
    ).copy()

    if df.empty:
        return pd.DataFrame()

    # --------------------------------------------------
    # CONDITION 1
    # PRICE CROSSED OVER DAILY SMA(20)
    # --------------------------------------------------

    condition_1 = (
        (df["daily_prev_close"] <= df["daily_prev_sma_20"]) &
        (df["daily_close"] > df["daily_sma_20"])
    )

    # --------------------------------------------------
    # CONDITION 2
    # PRICE >= WEEKLY SMA(20)
    # --------------------------------------------------

    condition_2 = (
        df["signal_week_close"] >= df["sma_20"]
    )

    # --------------------------------------------------
    # CONDITION 3
    # RSI(9) > 55
    # --------------------------------------------------

    condition_3 = (
        df["rsi_9"] > 55
    )

    # --------------------------------------------------
    # CONDITION 4
    # RSI(3) > RSI(9)
    #          > EMA(RSI(9), 3)
    #          > WMA(RSI(9), 21)
    # --------------------------------------------------

    condition_4 = (
        (df["rsi_3"] > df["rsi_9"]) &
        (df["rsi_9"] > df["ema_rsi_9_3"]) &
        (df["ema_rsi_9_3"] > df["wma_rsi_9_21"])
    )

    # --------------------------------------------------
    # CONDITION 5
    # RSI(EMA(21), 10) < 90
    # --------------------------------------------------

    condition_5 = (
        df["rsi_10_ema_21"] < 90
    )

    # --------------------------------------------------
    # CONDITION 6
    # RSI(EMA(21), 10) > 20
    # --------------------------------------------------

    condition_6 = (
        df["rsi_10_ema_21"] > 20
    )

    # --------------------------------------------------
    # CONDITION 7
    # RS > 0
    # --------------------------------------------------

    condition_7 = (
        df["rs"] > 0
    )

    # --------------------------------------------------
    # FINAL SCANNER FILTER
    # ALL CONDITIONS MUST BE TRUE
    # --------------------------------------------------

    final_filter = (
        condition_1 &
        condition_2 &
        condition_3 &
        condition_4 &
        condition_5 &
        condition_6 &
        condition_7
    )

    # --------------------------------------------------
    # RETURN SCANNER RESULTS
    # --------------------------------------------------

    return (
        df.loc[final_filter]
        .sort_values(
            ["signal_date", "symbol"]
        )
        .reset_index(drop=True)
    )
