# services/scanners/future_short/future_short_entry_engine.py

from datetime import date

import pandas as pd

from services.scanners.common.scanner_runner import run_scanner
from services.scanners.common.scanner_display_engine import display_engine

from services.scanners.future_short.future_short_data_engine import future_short_data_engine
from services.scanners.future_short.future_short_logic_engine import future_short_logic_engine



def future_short_entry_engine(
    asset_type: str = "yahoo_india_equity",
    start_year: int | None = None,
    lookback_years: int = 5,
    scanner_name="future_short",
) -> pd.DataFrame:

    return run_scanner(
        asset_type=asset_type,
        scanner_name=scanner_name,
        scanner_bias="SELL",
        data_func=future_short_data_engine,
        logic_func=future_short_logic_engine,
        display_func=display_engine,
        start_year=start_year or date.today().year,
        lookback_years=lookback_years,
    )
