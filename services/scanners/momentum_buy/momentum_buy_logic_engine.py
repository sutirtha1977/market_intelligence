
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
        # RSI(10) EMA(21) < 90.
        (df["signal_rsi_10_ema_21"] < 90) &
        # Relative strength (RS) > 0.
        (df["signal_rs"] > 0) &
        # Relative strength > its moving average.
        (df["signal_rs"] > df["signal_rs_ma"]) &
        # Relative strength moving average is rising.
        (df["signal_rs_ma_rising"] == True)
    )

    if asset_type == "yahoo_india_equity":
        india_filter = (
            # India equities only: weekly close >= INR 100.
            df["signal_close"] >= 100
        )
        signal_filter = signal_filter & india_filter

    return df.loc[signal_filter].copy()
