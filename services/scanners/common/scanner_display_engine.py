# services/scanners/common/scanner_display_engine.py
import pandas as pd


# --------------------------------------------------------------------------
def display_engine(df: pd.DataFrame) -> pd.DataFrame:

    if df is None or df.empty:
        return pd.DataFrame(
            columns=["ID", "SYMBOL", "DATE", "INDEX MAP"]
        )

    df = df.copy()

    # --------------------------------------------------
    # ENSURE COMMON COLUMNS
    # --------------------------------------------------
    if "associated_indices" not in df.columns:
        df["associated_indices"] = None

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
            "associated_indices": "Index Map"
        },
        inplace=True
    )

    # --------------------------------------------------
    # FINAL DISPLAY COLUMNS
    # --------------------------------------------------
    return (
        df[["ID", "Symbol", "Date", "Index Map"]]
        .reset_index(drop=True)
    )

# --------------------------------------------------------------------------
