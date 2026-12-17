
import os
from datetime import date
from typing import Callable

import pandas as pd

from config.logger import log
from config.paths import SCANNER_DIR

from services.common.cleanup_service import delete_files_in_folder

from services.scanners.common.scanner_signal_store import (
    save_scanner_signals
)


def run_scanner(
    asset_type: str,
    scanner_name: str,
    scanner_bias: str,
    data_func: Callable,
    logic_func: Callable,
    display_func: Callable,
    start_year: int | None = None,
    lookback_years: int = 5,
) -> pd.DataFrame:
    """
    Generic execution engine for all scanners.

    Args:
        asset_type: Asset category.
        scanner_name: Scanner name.
        scanner_bias: Signal direction (Buy or Sell).
        data_func: Function to extract market data.
        logic_func: Function to apply scanner conditions.
        display_func: Function to format current-year signals.
        start_year: Starting year for scanner execution.
        lookback_years: Number of years to process.

    Flow:
        1. Prepare scanner output folder.
        2. Clean previous CSV files.
        3. Extract data year by year.
        4. Apply scanner conditions.
        5. Save yearly signals to CSV.
        6. Upsert yearly signals into scanner_signals.
        7. Collect current-year signals.
        8. Format current-year signals for display.

    Returns:
        Formatted current-year signals.
    """

    try:

        # --------------------------------------------------
        # VALIDATE SCANNER BIAS
        # --------------------------------------------------

        scanner_bias = str(scanner_bias).strip().capitalize()

        if scanner_bias not in {"Buy", "Sell"}:
            raise ValueError(
                f"Invalid scanner_bias: {scanner_bias}. "
                f"Expected 'Buy' or 'Sell'."
            )

        start_year = start_year or date.today().year

        base_folder = os.path.join(
            SCANNER_DIR,
            scanner_name,
            asset_type
        )

        os.makedirs(
            base_folder,
            exist_ok=True
        )

        # --------------------------------------------------
        # CLEAN PREVIOUS SCANNER OUTPUT
        # --------------------------------------------------

        delete_files_in_folder(base_folder)

        current_signals = pd.DataFrame()

        total_saved = 0

        # --------------------------------------------------
        # YEARLY SCANNER EXECUTION
        # --------------------------------------------------

        for year in range(
            start_year,
            start_year - lookback_years,
            -1
        ):

            try:

                log(
                    f"🔍 Running scanner: "
                    f"{scanner_name} | "
                    f"Bias: {scanner_bias} | "
                    f"Asset: {asset_type} | "
                    f"Year: {year}"
                )

                # --------------------------------------------------
                # DATA EXTRACTION
                # --------------------------------------------------

                df = data_func(
                    asset_type,
                    f"{year}-01-01",
                    f"{year}-12-31"
                )

                if df is None or df.empty:

                    log(
                        f"⚠️ No data for {year}"
                    )

                    continue

                # --------------------------------------------------
                # SCANNER CONDITIONS
                # --------------------------------------------------

                signals = logic_func(
                    df,
                    asset_type
                )

                if signals is None or signals.empty:

                    log(
                        f"⚠️ No signals for {year}"
                    )

                    continue

                # --------------------------------------------------
                # SAVE YEARLY SIGNALS TO CSV
                # --------------------------------------------------

                file_path = os.path.join(
                    base_folder,
                    f"{scanner_name.upper()}_{year}.csv"
                )

                signals.to_csv(
                    file_path,
                    index=False
                )

                log(
                    f"✅ CSV saved | "
                    f"{scanner_name} | "
                    f"Year: {year} | "
                    f"Rows: {len(signals)}"
                )

                # --------------------------------------------------
                # SAVE SIGNALS TO POSTGRESQL
                # --------------------------------------------------

                saved_count = save_scanner_signals(
                    df=signals,
                    asset_type=asset_type,
                    scanner_name=scanner_name,
                    scanner_bias=scanner_bias
                )

                total_saved += saved_count

                # --------------------------------------------------
                # KEEP CURRENT YEAR SIGNALS FOR UI
                # --------------------------------------------------

                if year == start_year:

                    current_signals = signals.copy()

            except Exception as e:

                log(
                    f"❌ Error processing "
                    f"{scanner_name} | "
                    f"Asset: {asset_type} | "
                    f"Year: {year} | "
                    f"{type(e).__name__}: {e}"
                )

                continue

        # --------------------------------------------------
        # DISPLAY CURRENT YEAR SIGNALS
        # --------------------------------------------------

        if current_signals.empty:

            log(
                f"⚠️ No current-year signals: "
                f"{scanner_name}"
            )

            log(
                f"📊 Historical signals saved: "
                f"{total_saved}"
            )

            return pd.DataFrame()

        display_df = display_func(
            current_signals
        )

        # --------------------------------------------------
        # COMPLETION
        # --------------------------------------------------

        log(
            f"🏁 Scanner completed: "
            f"{scanner_name} | "
            f"Bias: {scanner_bias} | "
            f"Asset: {asset_type} | "
            f"Database records processed: {total_saved}"
        )

        return display_df

    except Exception as e:

        log(
            f"🚨 Fatal scanner error: "
            f"{scanner_name} | "
            f"{type(e).__name__}: {e}"
        )

        return pd.DataFrame()
