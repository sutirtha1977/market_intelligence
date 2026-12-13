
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

        "marketcap",

        "signal_rsi_3",
        "signal_rsi_9",
        "signal_ema_rsi_9_3",
        "signal_wma_rsi_9_21",

        "signal_obv",
        "signal_obv_sma_21",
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
    # CONDITION 1: RSI HIERARCHY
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
    # CONDITION 2: BULLISH OBV
    # -----------------------------------------------------

    obv_condition = (
        df["signal_obv"] >
        df["signal_obv_sma_21"]
    )

    # -----------------------------------------------------
    # CONDITION 3: MARKET CAP
    # -----------------------------------------------------

    marketcap_condition = (
        df["marketcap"] / 10_000_000 > 1000
    )

    # -----------------------------------------------------
    # FINAL FILTER
    # ALL THREE CONDITIONS MUST BE TRUE
    # -----------------------------------------------------

    final_filter = (
        rsi_condition &
        obv_condition &
        marketcap_condition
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
            ["signal_date", "symbol"]
        )
        .reset_index(drop=True)
    )


# --------------------------------------------------------------------------
