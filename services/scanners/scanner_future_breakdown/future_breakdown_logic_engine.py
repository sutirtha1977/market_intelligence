
# services/scanners/scanner_future_breakdown/future_breakdown_logic_engine.py

import pandas as pd

from config.india_futures import SYMBOL_START_DATE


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

        (df["prev_rsi_9"] > df["prev_wma_rsi_9_21"]) &

        (df["signal_rsi_9"] < df["signal_wma_rsi_9_21"]) &

        (
            df["signal_wma_rsi_9_21"] <
            df["prev_wma_rsi_9_21"]
        ) &

        (df["signal_rs"] < 0)
    )

    # ---------------------------------------------------------
    # RETURN QUALIFIED SIGNALS
    # ---------------------------------------------------------

    signals = df.loc[base_filter].copy()

    return signals


# --------------------------------------------------------------------------
