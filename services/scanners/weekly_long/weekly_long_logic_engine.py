# services/scanners/weekly_long/weekly_long_logic_engine.py

import pandas as pd

def weekly_long_logic_engine(df: pd.DataFrame, asset_type: str) -> pd.DataFrame:
    if df.empty:
        return df

    # The data engine prefilters rows to Relative Strength (RS) > 0.
    signal_filter = (
        
        # Weekly low <= the lowest low of the previous 4 weeks.
        (df["signal_low"] <= df["min_low_4w_ago"]) &
        # Current SMA(20) > SMA(20) from 2 weeks ago.
        (df["sma_20_2w_ago"] < df["signal_sma_20"]) &
        # Weekly close >= previous week's close.
        (df["signal_close"] >= df["close_1w_ago"]) &
        
        # RSI(3) > RSI(9).
        (df["signal_rsi_3"] > df["signal_rsi_9"]) &
        # RSI(9) > EMA(RSI(9), 3).
        (df["signal_rsi_9"] > df["signal_ema_rsi_9_3"]) &
        # EMA(RSI(9), 3) > WMA(RSI(9), 21).
        (df["signal_ema_rsi_9_3"] > df["signal_wma_rsi_9_21"]) &
        
        # RSI(3) > 50.
        (df["signal_rsi_3"] > 50) &
        
        # OBV > OBV SMA(13).
        (df["signal_obv"] > df["signal_obv_sma_13"]) &
        
        # Weekly price change < 10%.
        (df["signal_pct_price_change"] < 10)
    )

    return df.loc[signal_filter]