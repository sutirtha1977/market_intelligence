# services/scanners/momentum_buy/momentum_buy_logic_engine.py

import pandas as pd

def logic_engine(df: pd.DataFrame, asset_type: str) -> pd.DataFrame:
    if df is None or df.empty:
        return df


    signal_filter = (
        # Previous week RSI(3) < RSI(9).
        # (df["previous_rsi_3"] < df["previous_rsi_9"]) &

        # Current week RSI(3) > RSI(9).
        # (df["signal_rsi_3"] > df["signal_rsi_9"]) &

        # Previous week RSI(9) < WMA(RSI(9), 21).
        (df["previous_rsi_9"] < df["previous_wma_rsi_9_21"]) &

        # Current week RSI(9) > WMA(RSI(9), 21).
        (df["signal_rsi_9"] > df["signal_wma_rsi_9_21"]) &

        # Previous week EMA(RSI(9), 3) < WMA(RSI(9), 21).
        # (df["previous_ema_rsi_9_3"] < df["previous_wma_rsi_9_21"]) &

        # Current week EMA(RSI(9), 3) > WMA(RSI(9), 21).
        # (df["signal_ema_rsi_9_3"] > df["signal_wma_rsi_9_21"]) &

        # Current weekly SMA20 > previous weekly SMA20.
        # (df["signal_sma_20"] > df["previous_sma_20"]) &

        # Current weekly WMA(RSI(9), 21) between 30 and 50.
        (df["signal_wma_rsi_9_21"].between(30, 50)) &

        (df["signal_obv"] > df["signal_obv_sma_13"]) &
        
        # Weekly price change < 10%.
        (df["signal_pct_price_change"] < 10)
    )

        
    return df.loc[signal_filter].copy()
