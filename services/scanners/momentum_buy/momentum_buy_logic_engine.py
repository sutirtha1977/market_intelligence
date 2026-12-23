# services/scanners/momentum_buy/momentum_buy_logic_engine.py

import pandas as pd

def logic_engine(df: pd.DataFrame, asset_type: str) -> pd.DataFrame:
    if df is None or df.empty:
        return df

    ema_rsi = df["signal_ema_rsi_9_3"]
    rsi_ratio = df["signal_rsi_9"] / ema_rsi.where(ema_rsi != 0)

    signal_filter = (
        
        # RSI(3) > RSI(9).
        (df["signal_rsi_3"] > df["signal_rsi_9"]) &
        # RSI(9) / EMA(RSI(9), 3) < 1.2.
        (rsi_ratio < 1.2) &
        
        # EMA(RSI(9), 3) > WMA(RSI(9), 21).
        (df["signal_ema_rsi_9_3"] > df["signal_wma_rsi_9_21"]) &
        
        # WMA(RSI(9), 21) is between 30 and 50, inclusive.
        (df["signal_wma_rsi_9_21"].between(30, 50)) &

        # Weekly price change < 10%.
        (df["signal_pct_price_change"] < 10)
    )
        
    if asset_type == "yahoo_india_equity":
        india_filter = (
            # India equities only: weekly close >= INR 100.
            (df["signal_close"] >= 100) 
        )
        signal_filter = signal_filter & india_filter

    return df.loc[signal_filter].copy()
