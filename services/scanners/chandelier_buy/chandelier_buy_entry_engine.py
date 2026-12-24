"""Chandelier Buy scanner entry point."""

import pandas as pd

from services.scanners.chandelier_buy.chandelier_buy_data_engine import (
    REQUIRED_INDICATORS,
    data_logic,
)
from services.scanners.chandelier_buy.chandelier_buy_logic_engine import scanner_logic
from services.scanners.common.scanner_runner import run_scanner


def chandelier_buy_entry_engine(
    asset_type: str = "yahoo_india_equity",
    start_year: int | None = None,
    lookback_years: int = 5,
    scanner_name: str = "chandelier_buy",
) -> pd.DataFrame:
    """Run the scanner, store its signals and return them for display."""
    return run_scanner(
        asset_type=asset_type,
        scanner_name=scanner_name,
        scanner_bias="BUY",
        data_func=data_logic,
        logic_func=scanner_logic,
        start_year=start_year,
        lookback_years=lookback_years,
        required_indicators=REQUIRED_INDICATORS,
    )
