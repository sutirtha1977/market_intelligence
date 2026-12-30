"""Yahoo Finance prices, indicators and relative strength."""

from datetime import date

import streamlit as st

from config.db_config import ASSET_CHOICE_MAP, INDIA_EQUITY
from core.components import section_title, view_switch
from operations.ops_admin.operation_panel import Operation, render_operation, render_status
from services.equity.yahoo.yahoo_service import insert_yahoo_price_data
from services.indicator.indicator_engine import refresh_indicators
from services.indicator.rs_engine import run_rs_engine

MAX_LISTED = 20
ALL_MARKETS = "All markets"


def _asset(key: str) -> tuple[str, str]:
    label = st.selectbox("Market", list(ASSET_CHOICE_MAP), key=key)
    return label, ASSET_CHOICE_MAP[label]


def _price_message(label: str, failed: list[str]) -> str:
    if not failed:
        return f"{label} prices updated."
    listed = ", ".join(failed[:MAX_LISTED])
    more = f" and {len(failed) - MAX_LISTED} more" if len(failed) > MAX_LISTED else ""
    return f"{label} prices updated, except for {len(failed)} symbols: {listed}{more}."


def _price_operation() -> Operation:
    with st.container(key="panel_yahoo_prices"):
        section_title("What to update", "Existing bars in the date range are refreshed")
        asset_col, symbol_col, date_col = st.columns([1.1, 2.2, 1.1], vertical_alignment="bottom")
        with asset_col:
            label, asset_key = _asset("yahoo_price_asset")
        symbols = symbol_col.text_input(
            "Symbols", value="ALL", key="yahoo_symbols",
            help="ALL for the whole market, or a comma-separated list such as TCS, INFY.",
        ).strip()
        start = date_col.date_input(
            "Start date", date(1999, 1, 1), min_value=date(1980, 1, 1),
            max_value=date.today(), key="yahoo_start_date",
        )
    return Operation(
        "yahoo_prices", "Price data",
        f"Download daily, weekly and monthly {label} prices from Yahoo Finance.",
        "Update prices",
        lambda progress: insert_yahoo_price_data(
            asset_key, symbols or "ALL", f"{start:%Y-%m-%d}", progress
        ),
        lambda failed: _price_message(label, failed),
        icon="cloud_download",
    )


def _refresh_markets(choice: str, progress) -> int:
    """Refresh one market's indicators, or each in turn, naming it on the progress bar."""
    markets = list(ASSET_CHOICE_MAP) if choice == ALL_MARKETS else [choice]
    changed = 0
    for market in markets:
        changed += refresh_indicators(
            [ASSET_CHOICE_MAP[market]],
            lambda timeframe, done, total, market=market: progress(
                f"{market}, {timeframe}", done, total
            ),
        )
    return changed


def _indicator_operations() -> list[Operation]:
    with st.container(key="panel_yahoo_indicators"):
        section_title("Technical indicators", "The market chosen here does not affect relative strength")
        choice = st.selectbox(
            "Market", [ALL_MARKETS, *ASSET_CHOICE_MAP], key="yahoo_indicator_asset"
        )
    return [
        Operation(
            "yahoo_indicators", "Technical indicators",
            f"Recalculate indicators from stored prices for: {choice}.",
            "Refresh indicators",
            lambda progress: _refresh_markets(choice, progress),
            lambda count: f"Indicators refreshed for {choice}. {count:,} rows changed.",
        ),
        Operation(
            "yahoo_rs", "Relative strength (INDIA Equity only)",
            "Compare every India equity symbol with the Nifty 50. "
            "Run it after refreshing indicators.",
            "Update relative strength",
            lambda progress: run_rs_engine(INDIA_EQUITY, progress),
            lambda count: f"Relative strength updated. {count:,} rows changed.",
        ),
    ]


def handle_yahoo_operations() -> None:
    workflow = view_switch("Yahoo workflow", ["Prices", "Indicators"], key="yahoo_workflow")
    operations = [_price_operation()] if workflow == "Prices" else _indicator_operations()
    render_status(operations)
    for operation in operations:
        render_operation(operation)
