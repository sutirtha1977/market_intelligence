"""Momentum Long scanner entry point."""

import pandas as pd

from services.scanners.common.scanner_runner import run_scanner
from services.scanners.momentum_long.momentum_long_data_engine import (
    data_engine,
)
from services.scanners.momentum_long.momentum_long_logic_engine import logic_engine


def momentum_long_entry_engine(
    asset_type: str = "yahoo_india_equity",
    start_year: int | None = None,
    lookback_years: int = 5,
    scanner_name: str = "momentum_long",
) -> pd.DataFrame:
    """Run the scanner, store its signals and return them for display."""
    return run_scanner(
        asset_type=asset_type,
        scanner_name=scanner_name,
        scanner_bias="BUY",
        data_func=data_engine,
        logic_func=logic_engine,
        start_year=start_year,
        lookback_years=lookback_years,
    )
