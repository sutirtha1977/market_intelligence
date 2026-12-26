# services/strategy/scanner_strategyI/strategy_logic_engine.py

import pandas as pd


def logic_engine(df: pd.DataFrame, asset_type: str) -> pd.DataFrame:
    if df.empty:
        return df

    # The data engine prefilters on close: above the upper band, ₹100 and SMA 20/50/100/200.
    signal_filter = (

        # Volume > previous day's volume.
        (df["signal_volume"] > df["volume_1d_ago"]) &

        # Delivery % > previous day's. 0 means NSE published no figure.
        (df["deliv_per_1d_ago"] > 0) &
        (df["signal_deliv_per"] > 40) &
        (df["signal_deliv_per"] > df["deliv_per_1d_ago"]) &

        # Delivery quantity > previous day's.
        (df["deliv_qty_1d_ago"] > 0) &
        (df["signal_deliv_qty"] > df["deliv_qty_1d_ago"]) &

        # Close > previous day's close.
        (df["signal_close"] > df["close_1d_ago"]) &
        
        (df["signal_rs"] < 0) &
        (df["signal_rs"] < df["signal_rs_ma"])
    )

    return df.loc[signal_filter].reset_index(drop=True)
