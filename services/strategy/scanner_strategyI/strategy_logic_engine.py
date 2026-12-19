import pandas as pd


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

        "signal_wma_rsi_9_21",
        "signal_ema_rsi_9_3",
        "signal_rsi_9",

        "signal_pct_price_change",
        "signal_close",
        "signal_sma_20",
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
    # CONDITION 1: RSI HIERARCHY
    # -----------------------------------------------------

    rsi_condition = (
        (df["signal_wma_rsi_9_21"] > df["signal_ema_rsi_9_3"]) &
        (df["signal_ema_rsi_9_3"] > df["signal_rsi_9"])
    )

    # -----------------------------------------------------
    # CONDITION 2: PRICE CHANGE BETWEEN -5% AND 0%
    # -----------------------------------------------------

    price_change_condition = (
        (df["signal_pct_price_change"] >= -5) &
        (df["signal_pct_price_change"] < 0)
    )

    # -----------------------------------------------------
    # CONDITION 3: RELATIVE STRENGTH BELOW ZERO
    # -----------------------------------------------------

    rs_condition = (
        df["signal_rs"] < 0
    )

    # -----------------------------------------------------
    # CONDITION 4: CLOSE BELOW SMA 20
    # -----------------------------------------------------

    price_sma_condition = (
        df["signal_close"] < df["signal_sma_20"]
    )

    # -----------------------------------------------------
    # FINAL FILTER
    # -----------------------------------------------------

    final_filter = (
        rsi_condition &
        price_change_condition &
        price_sma_condition &
        rs_condition
    )

    result = df.loc[final_filter].copy()

    if result.empty:
        return pd.DataFrame()

    # -----------------------------------------------------
    # SORT RESULTS
    # -----------------------------------------------------

    return (
        result
        .sort_values(
            ["signal_date", "symbol"],
            ascending=[False, True]
        )
        .reset_index(drop=True)
    )


# --------------------------------------------------------------------------