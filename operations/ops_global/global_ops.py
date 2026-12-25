"""Global markets page: overview and one view per market."""

from functools import partial

from core.components import view_switch
from operations.ops_global.market_view import display_market
from operations.ops_global.overview_view import display_global_overview
from services.market.global_market_service import MARKETS

VIEWS = {
    "Overview": display_global_overview,
    **{label: partial(display_market, label, key) for label, key in MARKETS.items()},
}


def handle_global_market_operations() -> None:
    VIEWS[view_switch("Global market view", list(VIEWS), key="global_view")]()
