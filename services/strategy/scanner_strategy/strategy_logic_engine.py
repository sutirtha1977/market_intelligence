
# services/scanners/your_scanner/scanner_logic_engine.py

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

    df = df.dropna(subset=required_columns).copy()

    if df.empty:
        return pd.DataFrame()

    # -----------------------------------------------------
    # RSI HIERARCHY CONDITION
    # RSI 3 > RSI 9 > EMA RSI 9,3 > WMA RSI 9,21
    # -----------------------------------------------------

    final_filter = (
        (df["signal_rsi_3"] > df["signal_rsi_9"]) &
        (df["signal_rsi_9"] > df["signal_ema_rsi_9_3"]) &
        (df["signal_ema_rsi_9_3"] > df["signal_wma_rsi_9_21"])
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
