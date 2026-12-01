# services/scanners/scanner_momentum/momentum_scanner_entry.py

from datetime import date

import pandas as pd

from services.scanners.common.scanner_runner import run_scanner

from services.scanners.scanner_momentum.momentum_data_engine import data_engine
from services.scanners.scanner_momentum.momentum_logic_engine import logic_engine
# from services.scanners.scanner_momentum.momentum_display_engine import display_engine
from services.scanners.common.scanner_display_engine import display_engine


def momentum_entry_engine(
    asset_type: str = "yahoo_india_equity",
    start_year: int | None = None,
    lookback_years: int = 5,
    scanner_name="momentum",
) -> pd.DataFrame:

    return run_scanner(
        asset_type=asset_type,
        scanner_name=scanner_name,
        data_func=data_engine,
        logic_func=logic_engine,
        display_func=display_engine,
        start_year=start_year or date.today().year,
        lookback_years=lookback_years,
    )
