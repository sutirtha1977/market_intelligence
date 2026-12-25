"""Streamlit entry point: page configuration and routing."""

from collections.abc import Callable
from importlib import import_module
from pathlib import Path

import streamlit as st

from core.navigation import AppPage, run_navigation
from operations.common.queries import market_session

ASSETS = Path(__file__).parent / "core" / "assets"


def _lazy(module: str, function: str) -> Callable[[], None]:
    """Import a page module on first use, so startup loads only what it shows."""

    def render() -> None:
        getattr(import_module(f"operations.{module}"), function)()

    return render


PAGES = {
    "Markets": (
        AppPage(
            "home", "Market overview", "dashboard",
            "Index breadth, key rates and the latest headlines",
            _lazy("home_dashboard.home_view", "handle_home_operations"),
        ),
        AppPage(
            "symbol_operations", "Equity overview", "candlestick_chart",
            "Company profiles and price history across every market universe",
            _lazy("ops_symbols.symbols_ops", "handle_symbols_operations"),
        ),
        AppPage(
            "nse_index_overview", "NSE indices", "monitoring",
            "Trend, seasonality and momentum for India's exchange indices",
            _lazy("ops_nse.nse_ops", "handle_index_overview_operations"),
        ),
        AppPage(
            "global_markets", "Global markets", "public",
            "World indices, commodities, forex and crypto",
            _lazy("ops_global.global_ops", "handle_global_market_operations"),
        ),
        AppPage(
            "chart_operations", "Charts", "show_chart",
            "Candles, moving averages, RSI and OBV for any stored symbol",
            _lazy("ops_charts.chart_ops", "render_chart_operations"),
        ),
    ),
    "Research": (
        AppPage(
            "signal_operations", "Scanner signals", "notifications",
            "Stored signals from the last six months with current market data",
            _lazy("ops_signals.signals_ops", "handle_signals_operations"),
        ),
        AppPage(
            "scanner_operations", "Scanners", "radar",
            "Run rule-based scans and review each signal on its chart",
            _lazy("ops_scanners.scanner_ops", "handle_scanner_operations"),
        ),
        AppPage(
            "strategy_operations", "Strategy engine", "science",
            "Backtest strategy rules against stored history",
            _lazy("ops_strategy.strategy_ops", "handle_strategy_operations"),
        ),
    ),
    "System": (
        AppPage(
            "admin_operations", "System admin", "settings",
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
        initial_sidebar_state="auto",
    )
    st.logo(ASSETS / "logo.svg", icon_image=ASSETS / "mark.svg", size="large")
    run_navigation(PAGES, market_session)


if __name__ == "__main__":
    main()
