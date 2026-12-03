# services/scanners/scanner_future_breakdown/future_breakdown_logic_engine.py

import pandas as pd

from config.india_futures import SYMBOL_START_DATE


# --------------------------------------------------------------------------
def logic_engine(
    df: pd.DataFrame,
    asset_type: str
) -> pd.DataFrame:

    if df.empty:
        return df

    base_filter = (
        (df["prev_rsi_9"] > df["prev_wma_rsi_9_21"]) &
        (df["rsi_9"] < df["wma_rsi_9_21"]) &
        (df["wma_rsi_9_21"] < df["prev_wma_rsi_9_21"]) &
        (df["rs"] < 0)
    )

    # only for India equity
    if asset_type == "yahoo_india_equity":
        base_filter = base_filter & (df["signal_week_close"] >= 100)

    signals = df[base_filter]

    return signals