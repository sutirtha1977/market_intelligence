
# services/strategy/scanner_backtest/scanner_backtest.py

from datetime import date

import pandas as pd

from services.strategy.common.scanner_runner import run_scanner

from services.strategy.scanner_backtest.data_engine import data_logic
from services.strategy.scanner_backtest.logic_engine import scanner_logic
from services.strategy.scanner_backtest.display_engine import display_logic


def scanner_backtest(
    asset_type: str = "yahoo_india_equity",
    start_year: int | None = None,
    lookback_years: int = 5,
    scanner_name="play",
) -> pd.DataFrame:

    return run_scanner(
        asset_type=asset_type,
        scanner_name=scanner_name,
        data_func=data_logic,
        logic_func=scanner_logic,
        display_func=display_logic,
        start_year=start_year or date.today().year,
        lookback_years=lookback_years,
    )
