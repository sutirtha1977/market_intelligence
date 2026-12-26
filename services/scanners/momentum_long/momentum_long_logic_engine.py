# services/scanners/momentum_long/momentum_long_logic_engine.py

import pandas as pd


def logic_engine(df: pd.DataFrame, asset_type: str) -> pd.DataFrame:
    """Keep every row: the Momentum Long rules are in `momentum_long_data_engine`."""
    return df
