"""Shared input validation."""

import pandas as pd


def validate_dataframe_columns(
    df: pd.DataFrame,
    required_cols: list[str],
    context: str = "Operation",
) -> None:
    """Raise if `df` is not a non-empty DataFrame with the required columns."""
    if not isinstance(df, pd.DataFrame):
        raise TypeError(f"{context}: Expected DataFrame, got {type(df).__name__}")
    if df.empty:
        raise ValueError(f"{context}: DataFrame is empty")
    missing = [col for col in required_cols if col not in df.columns]
    if missing:
        raise ValueError(
            f"{context}: Missing columns {missing}. Available columns: {list(df.columns)}"
        )
