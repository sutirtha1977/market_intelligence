# services/scanners/scanner_momentum/momentum_logic_engine.py

import pandas as pd

# --------------------------------------------------------------------------
def logic_engine(
    df: pd.DataFrame,
    asset_type: str
) -> pd.DataFrame:

    df = df.copy()

    df["daily_signal"] = (
        # (df["rsi_3"] > 80) &
        # (df["rsi_9"] > 55) &
        # (df["rsi_10_ema_21"].between(50, 80)) &
        # (df["rsi_3"] / df["rsi_9"] >= 1.15) &
        # (df["rsi_9"] / df["ema_rsi_9_3"] < 1.2) &
        # (df["rsi_3"] >= df["rsi_9"]) &
        # (df["rsi_9"] >= df["ema_rsi_9_3"]) &
        # (df["ema_rsi_9_3"] >= df["wma_rsi_9_21"]) &
        # (df["wma_rsi_9_21"].between(30, 50)) &
        # # (df["pct_price_change"] < 5) &
        # (df["rs"] > df["rs_ma"]) &
        # (df["rs_ma_rising"] == True) &
        # (df["volume"] > df["sma_20_vol"])
        # (df["rsi_3"] / df["rsi_9"] >= 1.15) &
        (df["rsi_3"] >= df["rsi_9"]) &
        (df["rsi_9"] / df["ema_rsi_9_3"] < 1.2) &
        (df["ema_rsi_9_3"] > df["wma_rsi_9_21"]) &
        # (df["rsi_3"] < 60) &
        (df["wma_rsi_9_21"].between(30, 50)) &
        (df["rs"] > 0) &
        # (df["rs"] > df["rs_ma"]) &
        (df["rs_ma_rising"] == True)
    )

    return df[df["daily_signal"]]

# --------------------------------------------------------------------------