# services/strategy/scanner_strategyI/strategy_logic_engine.py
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
        "signal_rs",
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
    # CONDITION 2: RELATIVE STRENGTH BELOW ZERO
    # -----------------------------------------------------

    rs_condition = (
        df["signal_rs"] < 0
    )

    # -----------------------------------------------------
    # FINAL FILTER
    # -----------------------------------------------------

    final_filter = (
        rsi_condition &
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