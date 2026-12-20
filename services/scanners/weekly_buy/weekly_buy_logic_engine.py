# services/scanners/weekly_buy/weekly_buy_logic_engine.py

import pandas as pd


# --------------------------------------------------------------------------
def logic_engine(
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
        "marketcap",
        "signal_close",
        "signal_sma_20",
        "signal_low",
        "min_low_4w_ago",
        "sma_20_2w_ago",
        "close_1w_ago",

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
            f"Missing scanner columns for {asset_type}: {missing}"
        )

    # -----------------------------------------------------
    # REMOVE ROWS WITH MISSING REQUIRED VALUES
    # -----------------------------------------------------

    df = df.dropna(
        subset=required_columns
    ).copy()

    if df.empty:
        return pd.DataFrame()

    marketcap_condition = (
        pd.to_numeric(df["marketcap"], errors="coerce")
        .div(10_000_000)
        > 1000
    )

    final_filter = (
        (df["signal_close"] > df["signal_sma_20"]) &
        (df["signal_low"] <= df["min_low_4w_ago"]) &
        (df["sma_20_2w_ago"] < df["signal_sma_20"]) &
        (df["signal_close"] >= df["close_1w_ago"]) &
        (df["signal_rsi_3"] > df["signal_rsi_9"]) &
        (df["signal_rsi_9"] > df["signal_ema_rsi_9_3"]) &
        (df["signal_ema_rsi_9_3"] > df["signal_wma_rsi_9_21"]) &
        (df["signal_rsi_3"] > 50) &
        marketcap_condition
    )
    signals = df.loc[final_filter].copy()

    if signals.empty:
        return pd.DataFrame()

    return signals


# --------------------------------------------------------------------------