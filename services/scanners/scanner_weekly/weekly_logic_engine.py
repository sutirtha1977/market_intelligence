# services/scanners/scanner_weekly/weekly_logic_engine.py
import pandas as pd

def logic_engine(
    df: pd.DataFrame, 
    asset_type: str
) -> pd.DataFrame:

    if df.empty:
        return df

    base_filter = (
        (df["signal_week_close"] > df["sma_20"]) &
        (df["signal_week_low"] <= df["min_low_4w_ago"]) &
        (df["sma_20_2w_ago"] < df["sma_20"]) &
        (df["signal_week_close"] >= df["close_1w_ago"]) &
        (df["rsi_3"] > df["rsi_9"]) &
        (df["rsi_9"] > df["ema_rsi_9_3"]) &
        (df["ema_rsi_9_3"] > df["wma_rsi_9_21"]) &
        (df["rsi_3"] > 50) &
        (df["pct_price_change"] < 10)
    )

    # only for India equity
    if asset_type == "yahoo_india_equity":
        base_filter = base_filter & (df["signal_week_close"] >= 100)

    signals = df[base_filter]

    return signals

# --------------------------------------------------------------------------