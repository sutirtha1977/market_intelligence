"""Shape scanner output for display."""

import pandas as pd

CRORE = 10_000_000

# Scanner column -> display column, in display order.
DISPLAY_COLUMNS = {
    "symbol_id": "ID",
    "symbol": "Symbol",
    "signal_date": "Signal Date",
    "signal_timeframe": "Signal Timeframe",
    "sector": "Sector",
    "marketcap": "Market Cap (Cr)",
    "signal_open": "Open",
    "signal_high": "High",
    "signal_low": "Low",
    "signal_close": "Close",
}


def display_engine(df: pd.DataFrame) -> pd.DataFrame:
    """Return the display columns, newest signal first, market cap in crore."""
    if df is None or df.empty:
        return pd.DataFrame(columns=list(DISPLAY_COLUMNS.values()))
    out = df.reindex(columns=list(DISPLAY_COLUMNS))
    out["signal_date"] = pd.to_datetime(out["signal_date"], errors="coerce")
    out["marketcap"] = (
        pd.to_numeric(out["marketcap"], errors="coerce").div(CRORE).round(0)
    )
    return (
        out.sort_values("signal_date", ascending=False, na_position="last", kind="stable")
        .rename(columns=DISPLAY_COLUMNS)
        .reset_index(drop=True)
    )
