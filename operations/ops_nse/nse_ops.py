
# operations/ops_nse/nse_ops.py

from streamlit_option_menu import option_menu

from core.widgets import get_horizontal_tab_styles


# ----------------------------------------------------------
# LAZY LOADING
# ----------------------------------------------------------

def load_overview():
    from operations.ops_nse.index_view import display_index_overview
    display_index_overview()


def load_yearly_view():
    from operations.ops_nse.yearly_view import display_year_wise_heatmap
    display_year_wise_heatmap()


def load_indicators():
    from operations.ops_nse.indicators_view import display_index_indicators
    display_index_indicators()


# ----------------------------------------------------------
# MAIN
# ----------------------------------------------------------

def handle_index_overview_operations():

    tab_choice = option_menu(
        menu_title=None,
        options=["OVERVIEW", "YEARLY VIEW", "INDICATORS"],
        icons=[
            "table",
            "calendar-week",
            "graph-up"
        ],
        menu_icon="bar-chart-line",
        default_index=0,
        orientation="horizontal",
        styles=get_horizontal_tab_styles()
    )

    # ------------------------------------------------------
    # FAST ROUTER (NO SPINNER)
    # ------------------------------------------------------

    if tab_choice == "OVERVIEW":
        load_overview()

    elif tab_choice == "YEARLY VIEW":
        load_yearly_view()

    elif tab_choice == "INDICATORS":
        load_indicators()
