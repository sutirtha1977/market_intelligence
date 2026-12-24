"""NSE index data: the daily pipeline and one-time setup."""

import streamlit as st

from config.db_config import NSE_INDEX
from core.components import section_title, view_switch
from operations.ops_admin.operation_panel import (
    Operation,
    render_operation,
    render_sequence,
    render_status,
)
from services.indicator.indicator_engine import refresh_indicators
from services.nse import nse_data_service, nse_vix_service


def _changed(what: str):
    return lambda count: f"{what} updated. {count:,} rows changed."


# Order matters: later steps read what earlier ones write.
DAILY = [
    Operation(
        "incremental", "Index prices",
        "Download daily prices published since the last stored date.",
        "Update prices",
        lambda _: nse_data_service.upsert_nse_index_incremental(),
        lambda count: f"Index prices updated. {count:,} rows added." if count
        else "Index prices were already up to date.",
    ),
    Operation(
        "weekly_monthly", "Weekly and monthly bars",
        "Aggregate daily prices into weekly and monthly bars.",
        "Update bars",
        lambda progress: nse_data_service.update_weekly_monthly_for_all_symbols(
            NSE_INDEX, progress
        ),
        lambda _: "Weekly and monthly bars updated.",
    ),
    Operation(
        "indicators", "Indicators",
        "Recalculate technical indicators for every index.",
        "Update indicators",
        lambda progress: refresh_indicators([NSE_INDEX], progress),
        _changed("Indicators"),
    ),
    Operation(
        "srt", "Index SRT",
        "Recalculate each index's close over its 124-day average.",
        "Update SRT",
        lambda _: nse_data_service.update_nse_index_srt(),
        _changed("SRT"),
    ),
    Operation(
        "vix_prices", "VIX prices",
        "Copy India VIX closes from the stored index prices.",
        "Update VIX",
        lambda _: nse_vix_service.update_vix_daily_data(),
        _changed("VIX prices"),
    ),
    Operation(
        "vix_features", "VIX features",
        "Recalculate VIX averages, percentile and regime.",
        "Update features",
        lambda _: nse_vix_service.compute_vix_features_talib(),
        _changed("VIX features"),
    ),
]

ONE_TIME = [
    Operation(
        "constituents", "Index constituents",
        "Load the current members of each NIFTY index. Run when membership changes.",
        "Sync members",
        lambda _: nse_data_service.upsert_nifty_index_constituents(),
        lambda count: f"Index members updated. {count:,} new links.",
    ),
    Operation(
        "history", "Price history to 2017",
        "Backfill daily index prices from 2000 to 2017. Run once during setup.",
        "Load history",
        lambda _: nse_data_service.upsert_nse_index_history(),
        lambda _: "Index price history loaded.",
    ),
]


def handle_nse_operations() -> None:
    render_status(DAILY)
    workflow = view_switch("NSE workflow", ["Daily update", "One-time setup"], key="nse_workflow")
    if workflow == "One-time setup":
        for operation in ONE_TIME:
            render_operation(operation)
        return
    copy, action = st.columns([4, 1.4], vertical_alignment="center")
    with copy:
        section_title("Daily update", "Steps run in order and stop at the first failure")
    with action:
        render_sequence("Run all steps", DAILY, key="nse_run_all")
    for step, operation in enumerate(DAILY, start=1):
        render_operation(operation, step)
