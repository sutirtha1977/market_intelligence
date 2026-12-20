# services/scanners/weekly_buy/weekly_buy_logic_engine.py

import pandas as pd


def logic_engine(df: pd.DataFrame, asset_type: str) -> pd.DataFrame:
    if df.empty:
        return df

    signal_filter = (
        (df["signal_close"] > df["signal_sma_20"]) &
        (df["signal_low"] <= df["min_low_4w_ago"]) &
        (df["sma_20_2w_ago"] < df["signal_sma_20"]) &
        (df["signal_close"] >= df["close_1w_ago"]) &
        (df["signal_rsi_3"] > df["signal_rsi_9"]) &
        (df["signal_rsi_9"] > df["signal_ema_rsi_9_3"]) &
        (df["signal_ema_rsi_9_3"] > df["signal_wma_rsi_9_21"]) &
        (df["signal_rsi_3"] > 50) &
        (df["signal_pct_price_change"] < 10)
    )

    if asset_type == "yahoo_india_equity":
        market_cap_crores = df["marketcap"] / 10_000_000
        india_filter = (
            (df["signal_close"] >= 100) &
            (market_cap_crores > 500)
        )
        signal_filter = signal_filter & india_filter

    return df.loc[signal_filter]