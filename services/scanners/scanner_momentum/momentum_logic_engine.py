
# services/scanners/scanner_momentum/momentum_logic_engine.py

import pandas as pd


# --------------------------------------------------------------------------
def logic_engine(
    df: pd.DataFrame,
    asset_type: str
) -> pd.DataFrame:

    if df is None or df.empty:
        return df

    # ---------------------------------------------------------
    # RSI RATIO
    # ---------------------------------------------------------

    ema_rsi = df["signal_ema_rsi_9_3"]

    rsi_ratio = (
        df["signal_rsi_9"] /
        ema_rsi.where(ema_rsi != 0)
    )

    # ---------------------------------------------------------
    # MOMENTUM + RELATIVE STRENGTH FILTER
    # ---------------------------------------------------------

    base_filter = (

        # RSI MOMENTUM
        (df["signal_rsi_3"] > df["signal_rsi_9"]) &

        (
            rsi_ratio < 1.2
        ) &

        (
            df["signal_ema_rsi_9_3"] >
            df["signal_wma_rsi_9_21"]
        ) &

        (
            df["signal_wma_rsi_9_21"].between(30, 50)
        ) &

        # RSI TREND FILTER
        (df["signal_rsi_10_ema_21"] < 90) &

        # RELATIVE STRENGTH
        (df["signal_rs"] > 0) &

        (df["signal_rs"] > df["signal_rs_ma"]) &

        (df["signal_rs_ma_rising"] == True)
    )

    # ---------------------------------------------------------
    # INDIA EQUITY PRICE FILTER
    # ---------------------------------------------------------

    if asset_type == "yahoo_india_equity":
        base_filter &= (
            df["signal_close"] >= 100
        )

    # ---------------------------------------------------------
    # RETURN QUALIFIED SIGNALS
    # ---------------------------------------------------------

    signals = df.loc[base_filter].copy()

    return signals


# --------------------------------------------------------------------------
