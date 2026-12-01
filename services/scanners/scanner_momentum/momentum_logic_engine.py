# services/scanners/scanner_momentum/momentum_logic_engine.py

import pandas as pd

# --------------------------------------------------------------------------
def logic_engine(
    df: pd.DataFrame,
    asset_type: str
) -> pd.DataFrame:

    df = df.copy()

    df["daily_signal"] = (
        (df["rsi_3"] > df["rsi_9"]) &
        (df["rsi_9"] / df["ema_rsi_9_3"] < 1.2) &
        (df["ema_rsi_9_3"] > df["wma_rsi_9_21"]) &
        # (df["rsi_3"] < 60) &
        (df["wma_rsi_9_21"].between(30, 50)) &
        (df["rsi_10_ema_21"] < 90) &
        (df["rs"] > 0) &
        (df["rs"] > df["rs_ma"]) &
        (df["rs_ma_rising"] == True)
    )

    return df[df["daily_signal"]]

# --------------------------------------------------------------------------