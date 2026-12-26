"""Strategy engine page."""

from datetime import date

from core.components import empty_state, view_switch
from operations.common.scan_page import render_scan
from services.scanners.registry import STRATEGIES

# Reserved slots, shown so the roadmap stays visible.
PLANNED = ("Strategy II", "Strategy III")
FIRST_DELIVERY_YEAR = 2019  # NSE delivery figures start in October 2019


def handle_strategy_operations() -> None:
    titles = [strategy.title for strategy in STRATEGIES]
    title = view_switch("Strategy", [*titles, *PLANNED], key="strategy_choice")
    if title in PLANNED:
        empty_state(
            f"{title} has no rules yet",
            "Define it under services/strategy and add it to the scan registry.",
            "science",
        )
        return
    render_scan(
        next(strategy for strategy in STRATEGIES if strategy.title == title),
        default_lookback=date.today().year - FIRST_DELIVERY_YEAR + 1,
    )
