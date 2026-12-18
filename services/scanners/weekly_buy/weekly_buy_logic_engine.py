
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

        "signal_pct_price_change",
    ]

    # India equity-specific column
    if asset_type == "yahoo_india_equity":
        required_columns.append("signal_close")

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
    # CONDITION 1: CLOSE ABOVE SMA 20
    # -----------------------------------------------------

    close_condition = (
        df["signal_close"] > df["signal_sma_20"]
    )

    # -----------------------------------------------------
    # CONDITION 2: LOW TOUCHES 4-WEEK LOW
    # -----------------------------------------------------

    low_condition = (
        df["signal_low"] <= df["min_low_4w_ago"]
    )

    # -----------------------------------------------------
    # CONDITION 3: SMA 20 RISING
    # -----------------------------------------------------

    sma_condition = (
        df["sma_20_2w_ago"] < df["signal_sma_20"]
    )

    # -----------------------------------------------------
    # CONDITION 4: CLOSE ABOVE PREVIOUS WEEK CLOSE
    # -----------------------------------------------------

    previous_close_condition = (
        df["signal_close"] >= df["close_1w_ago"]
    )

    # -----------------------------------------------------
    # CONDITION 5: RSI HIERARCHY
    # -----------------------------------------------------

    rsi_condition = (
        (df["signal_rsi_3"] > df["signal_rsi_9"]) &
        (df["signal_rsi_9"] > df["signal_ema_rsi_9_3"]) &
        (
            df["signal_ema_rsi_9_3"] >
            df["signal_wma_rsi_9_21"]
        )
    )

    # -----------------------------------------------------
    # CONDITION 6: RSI 3 ABOVE 50
    # -----------------------------------------------------

    rsi_strength_condition = (
        df["signal_rsi_3"] > 50
    )

    # -----------------------------------------------------
    # CONDITION 7: PRICE CHANGE BELOW 10%
    # -----------------------------------------------------

    price_change_condition = (
        df["signal_pct_price_change"] < 10
    )

    # -----------------------------------------------------
    # FINAL FILTER
    # -----------------------------------------------------

    final_filter = (
        close_condition &
        low_condition &
        sma_condition &
        previous_close_condition &
        rsi_condition &
        rsi_strength_condition &
        price_change_condition
    )

    # -----------------------------------------------------
    # APPLY INDIA EQUITY-SPECIFIC CONDITION
    # -----------------------------------------------------

    if asset_type == "yahoo_india_equity":

        final_filter = (
            final_filter &
            (df["signal_close"] >= 100)
        )

    signals = df.loc[final_filter].copy()

    if signals.empty:
        return pd.DataFrame()

    # -----------------------------------------------------
    # SORT RESULTS
    # -----------------------------------------------------

    return (
        signals
        .sort_values(
            ["signal_date", "symbol"],
            ascending=[False, True]
        )
        .reset_index(drop=True)
    )


# --------------------------------------------------------------------------