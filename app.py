"""Streamlit entry point: page configuration and routing."""

from collections.abc import Callable
from importlib import import_module
from pathlib import Path

import streamlit as st

from core.navigation import AppPage, run_navigation
from core.tokens import is_dark
from operations.common.queries import market_session
from operations.common.tape import market_tape

ASSETS = Path(__file__).parent / "core" / "assets"


def _lazy(module: str, function: str) -> Callable[[], None]:
    """Import a page module on first use, so startup loads only what it shows."""

    def render() -> None:
        getattr(import_module(f"operations.{module}"), function)()

    return render


PAGES = {
    "Today": (
        AppPage(
            "market_today", "Market View", "wb_sunny",
            "India and global markets at a glance",
            _lazy("market_today.today_view", "handle_today_operations"),
            tape=False,
        ),
        AppPage(
            "market_status", "Market Status", "schedule",
            "NSE market status and FII and DII activity",
            _lazy("market_status.status_view", "handle_status_operations"),
        ),
    ),
    "Markets": (
        AppPage(
            "global_markets", "Global Markets", "public",
            "World indices, commodities, forex and crypto",
            _lazy("ops_global.global_ops", "handle_global_market_operations"),
        ),
        AppPage(
            "nse_index_overview", "NSE Indices", "monitoring",
            "Trend, seasonality and momentum for India's exchange indices",
            _lazy("ops_nse.nse_ops", "handle_index_overview_operations"),
        ),
        AppPage(
            "surveillance", "Surveillance & Monitoring", "visibility",
            "Stocks NSE has placed under watch or restriction",
            _lazy("surveillance.surveillance_view", "handle_surveillance_operations"),
        ),
    ),
    "Research": (
        AppPage(
            "symbol_operations", "Equity Data", "candlestick_chart",
            "Company profiles and price history for every market",
            _lazy("ops_symbols.symbols_ops", "handle_symbols_operations"),
        ),
        AppPage(
            "chart_operations", "Charts Preview", "show_chart",
            "Candles, moving averages, RSI and OBV for any stored symbol",
            _lazy("ops_charts.chart_ops", "render_chart_operations"),
        ),
        AppPage(
            "signal_operations", "Daily Signals", "notifications",
            "Stored signals from the last six months with current market data",
            _lazy("ops_signals.signals_ops", "handle_signals_operations"),
        ),
        AppPage(
            "scanner_operations", "Scanner Engine", "radar",
            "Run rule-based scans and review each signal on its chart",
            _lazy("ops_scanners.scanner_ops", "handle_scanner_operations"),
        ),
        AppPage(
            "strategy_operations", "Strategy Engine", "science",
            "Backtest strategy rules against stored history",
            _lazy("ops_strategy.strategy_ops", "handle_strategy_operations"),
        ),
    ),
    "System": (
        AppPage(
            "admin_operations", "System Admin", "settings",
            "Refresh market data and maintain the database",
            _lazy("ops_admin.admin_ops", "handle_admin_operations"),
        ),
    ),
}


def main() -> None:
    st.set_page_config(
        page_title="Analytics Platform",
        page_icon=":material/monitoring:",
        layout="wide",
        initial_sidebar_state=216,
    )
    logo = "logo-dark.svg" if is_dark() else "logo.svg"
    st.logo(ASSETS / logo, icon_image=ASSETS / "mark.svg", size="large")
    run_navigation(PAGES, market_session, market_tape)


if __name__ == "__main__":
    main()
