# services/scanners/future_short/future_short_logic_engine.py

import pandas as pd

# --------------------------------------------------------------------------
def logic_engine(
    df: pd.DataFrame,
    asset_type: str
) -> pd.DataFrame:

    if df is None or df.empty:
        return df

    # ---------------------------------------------------------
    # FUTURE BREAKDOWN CONDITIONS
    # ---------------------------------------------------------

    base_filter = (
        # Weekly close < SMA(20).
        # (df["signal_close"] < df["signal_sma_20"]) &
        # Weekly close < SMA(50).
        # (df["signal_close"] < df["signal_sma_50"]) &
        # Weekly close < SMA(100).
        # (df["signal_close"] < df["signal_sma_100"]) &
        # Weekly close < SMA(200).
        # (df["signal_close"] > df["signal_sma_200"]) & 
        
        # Previous week's RSI(9) is above WMA(RSI(9), 21).
        (df["prev_rsi_9"] > df["prev_wma_rsi_9_21"]) &
        # Current week's RSI(9) is below WMA(RSI(9), 21).
        (df["signal_rsi_9"] < df["signal_wma_rsi_9_21"]) &
        
        # Previous week's EMA(RSI(9), 3) is above WMA(RSI(9), 21).
        (df["prev_ema_rsi_9_3"] > df["prev_wma_rsi_9_21"]) &
        # Current week's EMA(RSI(9), 3) is below WMA(RSI(9), 21).
        (df["signal_ema_rsi_9_3"] < df["signal_wma_rsi_9_21"]) &     
        
        # RSI(9) < EMA(RSI(9), 3).
        (df["signal_rsi_9"] < df["signal_ema_rsi_9_3"]) &
        # WMA(RSI(9), 21) is below its previous week's value.
        (
            df["signal_wma_rsi_9_21"] <
            df["prev_wma_rsi_9_21"]
        ) &
        # Relative strength (RS) is negative.
        (df["signal_rs"] < 0) 
        # (df["signal_ce_direction"] == -1)
    )

    # ---------------------------------------------------------
    # RETURN QUALIFIED SIGNALS
    # ---------------------------------------------------------

    signals = df.loc[base_filter].copy()

    return signals

# --------------------------------------------------------------------------
