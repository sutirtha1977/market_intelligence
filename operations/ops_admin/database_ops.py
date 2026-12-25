"""Database schema and reference data."""

import streamlit as st

from core.components import view_switch
from database.create_equity_database import create_equity_database
from database.equity.drop_tables import TABLES_TO_DROP
from operations.ops_admin.operation_panel import (
    Operation,
    render_operation,
    render_status,
)
from services.common.holiday_service import upsert_nse_holidays
from services.nse.nse_bhavcopy_service import update_nse_bhavcopy
from services.nse.nse_future_service import refresh_india_equity_futures
from services.symbol.symbol_service import refresh_symbols, refresh_yahoo_symbol_info


def _profiles_message(stats) -> str:
    return (
        f"Company information updated for {stats['success']:,} of {stats['total']:,} symbols. "
        f"{stats['failed']:,} had none available."
    )


def _bhavcopy_message(result) -> str:
    message = f"{result.downloaded:,} new files downloaded. {result.changed:,} price rows updated."
    if result.missing:
        message += f" NSE had no usable file for {len(result.missing):,} traded days; see the log."
    return message


SCHEMA = [
    Operation(
        "create_database", "Create or update tables",
        "Adds missing tables, columns and indexes. Existing data is kept.",
        "Update schema",
        lambda _: create_equity_database(),
        lambda _: "The schema is up to date.",
        icon="build",
    ),
    Operation(
        "rebuild_all", "Rebuild all tables",
        "Drops and recreates every table: symbols, company information, prices, indicators, "
        "SRT, VIX, holidays and scanner signals. All of it must be loaded again afterwards.",
        "Drop and rebuild",
        lambda _: create_equity_database(drop_existing=True),
        lambda _: (
            "All tables were recreated empty. Import symbols and holidays, then load prices, "
            "indicators and scans again."
        ),
        confirm=f"Permanently delete all data in {len(TABLES_TO_DROP)} tables, including prices and symbols",
        icon="restart_alt",
    ),
]

REFERENCE = [
    Operation(
        "bhavcopy", "NSE security bhavcopy",
        "Downloads NSE's daily files since 30 September 2019 and adds traded quantity, turnover, "
        "trades and delivery figures to India equity daily prices. Load Yahoo prices first. The "
        "first run takes a long time; if it stops, run it again to continue.",
        "Update bhavcopy",
        update_nse_bhavcopy,
        _bhavcopy_message,
        icon="download",
    ),
    Operation(
        "futures", "Futures list",
        "Marks the India equity symbols that have listed futures, from NSE's published list.",
        "Update futures",
        lambda _: refresh_india_equity_futures(),
        lambda count: f"{count:,} symbols are marked as having futures.",
    ),
    Operation(
        "symbol_info", "Company information",
        "Downloads company profiles from Yahoo Finance for active India equity symbols. "
        "Takes several minutes; progress is saved as it goes.",
        "Update information",
        lambda _: refresh_yahoo_symbol_info(),
        _profiles_message,
        icon="apartment",
    ),
    Operation(
        "refresh_symbols", "Import symbol master",
        "Loads data/symbols_master.xlsx. The import also clears stored prices, indicators "
        "and company information for every market in the workbook, and deletes the downloaded "
        "NSE bhavcopy files.",
        "Import symbols",
        lambda _: refresh_symbols(),
        lambda count: (
            f"{count:,} symbols imported. Reload prices, refresh indicators, then update the bhavcopy."
        ),
        confirm="Delete stored prices, indicators, company information and downloaded bhavcopy files",
        icon="upload_file",
    ),
    Operation(
        "holidays", "NSE holiday calendar",
        "Loads data/nse_holiday_lists.csv.",
        "Update calendar",
        lambda _: upsert_nse_holidays(),
        lambda count: f"{count:,} holidays stored.",
        icon="event",
    ),
]


def handle_database_operations() -> None:
    render_status([*SCHEMA, *REFERENCE])
    view = view_switch("Database workflow", ["Reference data", "Schema"], key="database_view")
    for operation in SCHEMA if view == "Schema" else REFERENCE:
        render_operation(operation)
    st.caption("Full details of every run are written to logs/app.log.")
