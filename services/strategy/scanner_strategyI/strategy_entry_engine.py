"""Strategy I entry point."""

import pandas as pd

from services.scanners.common.scanner_runner import run_scanner
from services.strategy.scanner_strategyI.strategy_data_engine import (
    REQUIRED_INDICATORS,
    data_logic,
)
from services.strategy.scanner_strategyI.strategy_logic_engine import logic_engine


def strategy_entry_engine(
    asset_type: str = "yahoo_india_equity",
    start_year: int | None = None,
    lookback_years: int = 5,
    scanner_name: str = "strategy",
) -> pd.DataFrame:
    """Backtest the strategy to CSV and return the start year's signals."""
    return run_scanner(
        asset_type=asset_type,
        scanner_name=scanner_name,
        scanner_bias=None,
        data_func=data_logic,
        logic_func=logic_engine,
        start_year=start_year,
        lookback_years=lookback_years,
        save_signals=False,
        start_year_only=True,
        required_indicators=REQUIRED_INDICATORS,
    )
