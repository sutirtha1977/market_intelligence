# services/scanners/weekly_long/weekly_long_logic_engine.py

import pandas as pd


def weekly_long_logic_engine(df: pd.DataFrame, asset_type: str) -> pd.DataFrame:
    """Keep every row: the Weekly Long rules are in `weekly_long_data_engine`."""
    return df
