# services/scanners/weekly_buy/weekly_buy_logic_engine.py

import pandas as pd


def logic_engine(df: pd.DataFrame, asset_type: str) -> pd.DataFrame:
    if df.empty:
        return df

    # The data engine prefilters rows to Relative Strength (RS) > 0.
    signal_filter = (
        # Weekly close > SMA(20).
        (df["signal_close"] > df["signal_sma_20"]) &
        # Weekly close > SMA(50).
        (df["signal_close"] > df["signal_sma_50"]) &
        # Weekly close > SMA(100).
        (df["signal_close"] > df["signal_sma_100"]) &
        # Weekly close > SMA(200).
        (df["signal_close"] > df["signal_sma_200"]) &        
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
        # Weekly price change < 10%.
        (df["signal_pct_price_change"] < 10)
    )

    if asset_type == "yahoo_india_equity":
        market_cap_crores = df["marketcap"] / 10_000_000
        india_filter = (
            # India equities only: weekly close >= INR 100.
            (df["signal_close"] >= 100) &
            # India equities only: market cap > INR 500 crore.
            (market_cap_crores > 500)
        )
        signal_filter = signal_filter & india_filter

    return df.loc[signal_filter]