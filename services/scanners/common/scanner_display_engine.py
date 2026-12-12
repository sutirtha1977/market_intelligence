
# services/scanners/common/scanner_display_engine.py

import pandas as pd

# --------------------------------------------------------------------------
def display_engine(df: pd.DataFrame) -> pd.DataFrame:

    display_columns = [
        "ID",
        "Symbol",
        "Date",
        "Signal High",
        "Signal Low",
        "Signal Close",
        "Signal Open",
        "Signal % Change"
    ]

    if df is None or df.empty:
        return pd.DataFrame(columns=display_columns)

    df = df.copy()

    # --------------------------------------------------
    # ENSURE COMMON COLUMNS
    # --------------------------------------------------
    required_columns = [
        "signal_high",
        "signal_low",
        "signal_close",
        "signal_open",
        "signal_pct_price_change"
    ]

    for col in required_columns:
        if col not in df.columns:
            df[col] = None

    # --------------------------------------------------
    # DATE HANDLING
    # --------------------------------------------------
    df["signal_date"] = pd.to_datetime(
        df["signal_date"],
        errors="coerce"
    ).dt.strftime("%d-%b-%Y")

    # --------------------------------------------------
    # RENAME COLUMNS
    # --------------------------------------------------
    df.rename(
        columns={
            "symbol_id": "ID",
            "symbol": "Symbol",
            "signal_date": "Date",
            "signal_open": "Signal Open",
            "signal_high": "Signal High",
            "signal_low": "Signal Low",
            "signal_close": "Signal Close",
            "signal_pct_price_change": "Signal % Change"
        },
        inplace=True
    )

    # --------------------------------------------------
    # FINAL DISPLAY COLUMNS
    # --------------------------------------------------
    return (
        df[display_columns]
        .reset_index(drop=True)
    )

# --------------------------------------------------------------------------
