# services/strategy/scanner_strategyI/strategy_logic_engine.py

import pandas as pd


def logic_engine(
    df: pd.DataFrame,
    asset_type: str
) -> pd.DataFrame:

    if df.empty:
        return df

    if asset_type == "yahoo_india_equity":

        market_cap_crores = df["marketcap"] / 10_000_000

        india_filter = (
            # India equities only: daily close >= INR 100.
            (df["signal_close"] >= 100) &
            # India equities only: market cap > INR 1000 crore.
            (market_cap_crores > 1000) &
            # Daily price change < 5%.
            (df["signal_pct_price_change"] < 5)
        )

        return df.loc[india_filter].reset_index(drop=True)

    return df.reset_index(drop=True)
