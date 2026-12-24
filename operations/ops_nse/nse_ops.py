"""NSE indices page: overview, yearly returns and RSI crossovers."""

from core.components import view_switch
from operations.ops_nse.index_view import display_index_overview
from operations.ops_nse.indicators_view import display_index_indicators
from operations.ops_nse.yearly_view import display_year_wise_heatmap

VIEWS = {
    "Overview": display_index_overview,
    "Yearly returns": display_year_wise_heatmap,
    "RSI crossovers": display_index_indicators,
}


def handle_index_overview_operations() -> None:
    VIEWS[view_switch("NSE view", list(VIEWS), key="nse_view")]()
