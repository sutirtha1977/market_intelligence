# services/scanners/chandelier_buy/chandelier_buy_entry_engine.py

from datetime import date

import pandas as pd

from services.scanners.common.scanner_runner import run_scanner
from services.scanners.common.scanner_display_engine import display_engine

from services.scanners.chandelier_buy.chandelier_buy_data_engine import data_logic
from services.scanners.chandelier_buy.chandelier_buy_logic_engine import scanner_logic



def chandelier_buy_entry_engine(
    asset_type: str = "yahoo_india_equity",
    start_year: int | None = None,
    lookback_years: int = 5,
    scanner_name="chandelier_buy",
) -> pd.DataFrame:

    return run_scanner(
        asset_type=asset_type,
        scanner_name=scanner_name,
        scanner_bias="BUY",
        data_func=data_logic,
        logic_func=scanner_logic,
        display_func=display_engine,
        start_year=start_year or date.today().year,
        lookback_years=lookback_years,
    )
