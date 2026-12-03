# services/scanners/common/scanner_display_engine.py

import pandas as pd


# --------------------------------------------------------------------------
def display_engine(df: pd.DataFrame) -> pd.DataFrame:

    display_columns = [
        "ID",
        "Symbol",
        "Date",
        "Signal Week Open",
        "Signal Week High",
        "Signal Week Low",
        "Signal Week Close",
        "Pct Price Change",
        "Index Map"
    ]

    if df is None or df.empty:
        return pd.DataFrame(columns=display_columns)

    df = df.copy()

    # --------------------------------------------------
    # ENSURE COMMON COLUMNS
    # --------------------------------------------------
    required_columns = [
        "associated_indices",
        "signal_week_open",
        "signal_week_high",
        "signal_week_low",
        "signal_week_close",
        "pct_price_change"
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
            "signal_week_open": "Signal Week Open",
            "signal_week_high": "Signal Week High",
            "signal_week_low": "Signal Week Low",
            "signal_week_close": "Signal Week Close",
            "pct_price_change": "Pct Price Change",
            "associated_indices": "Index Map"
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