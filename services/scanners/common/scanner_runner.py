"""Shared execution engine for scanners and strategies."""

from collections.abc import Callable
from datetime import date

import pandas as pd

from config.logger import log
from config.paths import SCANNER_DIR
from database.equity.indicators import INDICATOR_COLUMNS
from services.scanners.common.scanner_display_engine import display_engine
from services.scanners.common.scanner_signal_store import (
    normalize_bias,
    save_scanner_signals,
)


class MissingIndicatorsError(RuntimeError):
    """A scan needs indicator columns that the schema does not store."""


def missing_indicators(required: tuple[str, ...]) -> list[str]:
    """Return the required indicator columns absent from the current schema."""
    return [name for name in required if name not in INDICATOR_COLUMNS]


def run_scanner(
    asset_type: str,
    scanner_name: str,
    scanner_bias: str | None,
    data_func: Callable[[str, str, str], pd.DataFrame],
    logic_func: Callable[[pd.DataFrame, str], pd.DataFrame],
    display_func: Callable[[pd.DataFrame], pd.DataFrame] = display_engine,
    start_year: int | None = None,
    lookback_years: int = 5,
    *,
    save_signals: bool = True,
    start_year_only: bool = False,
    required_indicators: tuple[str, ...] = (),
) -> pd.DataFrame:
    """Scan year by year, store the results and return signals for display.

    Args:
        scanner_bias: "Buy" or "Sell". Only needed when `save_signals` is True.
        save_signals: Upsert into `scanner_signals` (scanners) or only write
            CSV files (strategy backtests).
        start_year_only: Return only the first scanned year's signals.
        required_indicators: Columns to check before anything is changed.

    Each year is independent. Years that fail are listed in
    `result.attrs["failed_years"]`; if every year fails, the last error is
    raised. CSV files from the previous run are replaced only by a run that
    completed, so a failing scan never destroys earlier output.
    """
    absent = missing_indicators(required_indicators)
    if absent:
        raise MissingIndicatorsError(
            f"{scanner_name} needs indicator columns that are not stored: "
            f"{', '.join(absent)}"
        )
    bias = normalize_bias(scanner_bias) if save_signals else None

    start_year = start_year or date.today().year
    years = range(start_year, start_year - lookback_years, -1)
    folder = SCANNER_DIR / scanner_name / asset_type
    folder.mkdir(parents=True, exist_ok=True)

    collected: list[pd.DataFrame] = []
    written = set()
    failed: dict[int, Exception] = {}
    for year in years:
        try:
            candidates = data_func(asset_type, f"{year}-01-01", f"{year}-12-31")
            signals = (
                logic_func(candidates, asset_type) if not candidates.empty else candidates
            )
            log(f"{scanner_name} | {asset_type} | {year} | signals={len(signals)}")
            if signals.empty:
                continue
            if save_signals:
                save_scanner_signals(signals, asset_type, scanner_name, bias)
            path = folder / f"{scanner_name.upper()}_{year}.csv"
            signals.to_csv(path, index=False)
            written.add(path)
            if year == start_year or not start_year_only:
                collected.append(signals)
        except Exception as exc:
            log(f"{scanner_name} failed for {year}: {type(exc).__name__}: {exc}", "error")
            failed[year] = exc

    if len(failed) == len(years):
        raise failed[years[-1]]
    if not failed:
        for path in set(folder.glob("*.csv")) - written:
            path.unlink()

    result = (
        display_func(pd.concat(collected, ignore_index=True))
        if collected
        else display_func(pd.DataFrame())
    )
    result.attrs["failed_years"] = sorted(failed)
    return result
