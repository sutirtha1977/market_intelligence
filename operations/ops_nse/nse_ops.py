"""NSE indices page: overview, data table, SRT, yearly returns and RSI crossovers."""

from functools import partial

from config.db_config import NSE_INDEX
from core.components import view_switch
from operations.ops_global.market_view import display_market
from operations.ops_nse.index_view import display_index_overview
from operations.ops_nse.indicators_view import display_index_indicators
from operations.ops_nse.overview_view import display_nse_overview
from operations.ops_nse.yearly_view import display_year_wise_heatmap

VIEWS = {
    "Overview": display_nse_overview,
    "NSE Data": partial(display_market, "NSE Data", NSE_INDEX),
    "SRT": display_index_overview,
    "Yearly returns": display_year_wise_heatmap,
    "RSI crossovers": display_index_indicators,
}


def handle_index_overview_operations() -> None:
    VIEWS[view_switch("NSE view", list(VIEWS), key="nse_view")]()
