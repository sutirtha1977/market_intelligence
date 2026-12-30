"""Loads that need to run every day."""

import streamlit as st

from core.components import section_title
from operations.ops_admin.operation_panel import (
    Operation,
    render_operation,
    render_sequence,
    render_status,
)
from services.nse.nse_bhavcopy_service import update_nse_bhavcopy
from services.nse.nse_future_service import refresh_india_equity_futures
from services.symbol.symbol_service import refresh_yahoo_symbol_info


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


DAILY = [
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
        "futures", "NSE Futures list",
        "Marks the India equity symbols that have listed futures, from NSE's published list.",
        "Update futures",
        lambda _: refresh_india_equity_futures(),
        lambda count: f"{count:,} symbols are marked as having futures.",
    ),
    Operation(
        "symbol_info", "Company information (Yahoo Data)",
        "Downloads company profiles from Yahoo Finance for active India equity symbols. "
        "Takes several minutes; progress is saved as it goes.",
        "Update information",
        lambda _: refresh_yahoo_symbol_info(),
        _profiles_message,
        icon="apartment",
    ),
]


def handle_daily_operations() -> None:
    render_status(DAILY)
    copy, action = st.columns([4, 1.4], vertical_alignment="center")
    with copy:
        section_title("Daily run", "Steps run in order and stop at the first failure")
    with action:
        render_sequence("Run all steps", DAILY, key="daily_run_all")
    for step, operation in enumerate(DAILY, start=1):
        render_operation(operation, step)
