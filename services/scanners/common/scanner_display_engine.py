# services/scanners/common/scanner_display_engine.py

import pandas as pd


# --------------------------------------------------------------------------
def display_engine(df: pd.DataFrame) -> pd.DataFrame:

    display_columns = [
        "ID",
        "Symbol",
        "Signal Date",
        "Signal Timeframe",
        "Sector",
        "Market Cap (Cr)",
        "signal_high",
        "signal_low",
        "signal_close",
        "signal_open",
    ]

    if df is None or df.empty:
        return pd.DataFrame(columns=display_columns)

    df = df.copy()

    # --------------------------------------------------
    # ENSURE COMMON COLUMNS
    # --------------------------------------------------

    required_columns = [
        "symbol_id",
        "symbol",
        "signal_date",
        "signal_timeframe",
        "marketcap",
        "sector",
        "signal_high",
        "signal_low",
        "signal_close",
        "signal_open",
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
    )

    # --------------------------------------------------
    # SORT BY SIGNAL DATE (LATEST FIRST)
    # --------------------------------------------------

    df = df.sort_values(
        by="signal_date",
        ascending=False,
        na_position="last"
    )

    # --------------------------------------------------
    # FORMAT SIGNAL DATE FOR DISPLAY
    # --------------------------------------------------

    df["signal_date"] = df["signal_date"].dt.strftime("%d-%b-%Y")

    # --------------------------------------------------
    # MARKET CAP FORMATTING (₹ CRORES)
    # --------------------------------------------------

    df["marketcap"] = (
        pd.to_numeric(df["marketcap"], errors="coerce")
        .div(10_000_000)
        .round(0)
    )

    # --------------------------------------------------
    # RENAME COLUMNS
    # --------------------------------------------------

    df.rename(
        columns={
            "symbol_id": "ID",
            "symbol": "Symbol",
            "signal_date": "Signal Date",
            "signal_timeframe": "Signal Timeframe",
            "sector": "Sector",
            "marketcap": "Market Cap (Cr)"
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
