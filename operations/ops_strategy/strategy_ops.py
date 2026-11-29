# operations/ops_strategy/strategy_ops.py

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

import pandas as pd
import streamlit as st

from config.db_config import ASSET_CHOICE_MAP
from core.ui_helpers import action_button
from core.widgets import style_selectbox

from services.strategy.strategy_builder.strategy_service_builder import strategy_builder


# --------------------------------------------------------------------------
# STYLE
# --------------------------------------------------------------------------

PAGE_STYLE = """
<style>
[data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .btn-col)
    [data-testid="stElementContainer"],
[data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .btn-col)
    [data-testid="stButton"] {
    width: 100% !important;
}

[data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .btn-col)
    button:not([data-testid^="stNumberInputStep"]) {
    width: 100% !important;
    height: 2.75rem;
    justify-content: center;
    white-space: nowrap;
}

[data-testid="stElementContainer"]:has(.btn-col) {
    display: none;
}
</style>
"""


# --------------------------------------------------------------------------
# PARAMETERS
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Param:
    """Defines a strategy parameter and its Streamlit widget."""

    key: str
    label: str
    build: Callable[[str, str], Any]


def asset_param() -> Param:
    """
    Create the asset selection parameter from ASSET_CHOICE_MAP.
    """

    def build(label: str, key: str):
        choice = st.selectbox(
            label,
            list(ASSET_CHOICE_MAP),
            key=key,
        )

        return ASSET_CHOICE_MAP[choice]

    return Param(
        key="asset_type",
        label="Asset type",
        build=build,
    )


def start_year_param() -> Param:

    def build(label: str, key: str):
        current_year = datetime.now().year

        return int(
            st.number_input(
                label,
                min_value=2000,
                max_value=current_year,
                value=current_year,
                key=key,
                help="First year of the scan.",
            )
        )

    return Param(
        key="start_year",
        label="Start year",
        build=build,
    )


def lookback_param(default: int = 20) -> Param:

    def build(label: str, key: str):
        return int(
            st.number_input(
                label,
                min_value=1,
                max_value=20,
                value=default,
                key=key,
                help="How many years of history each signal looks back over.",
            )
        )

    return Param(
        key="lookback_years",
        label="Lookback years",
        build=build,
    )


def strategy_params() -> tuple[Param, ...]:
    """
    Return the parameter configuration for a strategy.
    """

    return (
        asset_param(),
        start_year_param(),
        lookback_param(),
    )


# --------------------------------------------------------------------------
# STRATEGIES
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Strategy:
    key: str
    title: str
    description: str
    params: tuple[Param, ...]
    run: Callable[..., Any]
    button: str
    conditions: tuple[str, ...] = ()

    @property
    def results_key(self) -> str:
        return f"strategy_{self.key}_results"


STRATEGIES = (
    Strategy(
        key="builder",
        title="Strategy builder",
        description="Build and backtest a strategy.",
        params=strategy_params(),
        run=strategy_builder,
        button="Run Strategy",
    ),
)


# --------------------------------------------------------------------------
# SESSION STATE
# --------------------------------------------------------------------------

for _strategy in STRATEGIES:
    st.session_state.setdefault(_strategy.results_key, None)

st.session_state.setdefault("scanner_backtest_message", None)


# --------------------------------------------------------------------------
# RESULTS
# --------------------------------------------------------------------------

DATE_COLUMNS = ("signal_date", "Date", "Signal Date")


def _signals_frame(data: Any) -> pd.DataFrame | None:
    """
    Normalize strategy output into a DataFrame.

    Supports:
        DataFrame
        Tuple (backtest_df, display_df)

    For tuple results, the second element is displayed.
    """

    if isinstance(data, tuple):
        if len(data) > 1:
            return data[1]

        return data[0] if data else None

    return data


def _prepare_signals(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, str | None]:
    """
    Clean column names, parse the date column and sort by date.
    """

    table = df.copy()

    table.columns = [
        str(col).strip()
        for col in table.columns
    ]

    date_col = next(
        (col for col in DATE_COLUMNS if col in table.columns),
        None,
    )

    if date_col:
        # Text dates (DD-Mon-YYYY) are parsed; real dates are left as they are
        if not pd.api.types.is_datetime64_any_dtype(table[date_col]):
            table[date_col] = pd.to_datetime(
                table[date_col].astype(str).str.strip(),
                format="%d-%b-%Y",
                errors="coerce",
            )

        table = (
            table.sort_values(
                by=date_col,
                ascending=True,
                kind="stable",
            )
            .reset_index(drop=True)
        )

    return table, date_col


def render_results(strategy: Strategy) -> None:
    """
    Display strategy results as a standard, non-interactive dataframe.
    """

    st.markdown("##### Signals")

    data = st.session_state.get(strategy.results_key)

    if data is None:
        st.caption(
            "Set the parameters and run the scanner to see signals here."
        )
        return

    df = _signals_frame(data)

    if not isinstance(df, pd.DataFrame) or df.empty:
        st.info("The scan returned no signals.")
        return

    try:
        table, date_col = _prepare_signals(df)

        st.caption(f"{len(table):,} signals")

        column_config = (
            {
                date_col: st.column_config.DateColumn(
                    date_col,
                    format="DD-MMM-YYYY",
                )
            }
            if date_col
            else None
        )

        st.dataframe(
            table,
            width="stretch",
            hide_index=True,
            column_config=column_config,
        )

    except Exception as e:
        st.error(f"Could not prepare the signals table: {e}")


# --------------------------------------------------------------------------
# PAGE
# --------------------------------------------------------------------------

def render_strategy(strategy: Strategy) -> None:
    """
    Render strategy parameters on the left and results on the right.
    """

    params_col, results_col = st.columns(
        [1.1, 3],
        gap="medium",
    )

    with params_col, st.container(border=True):

        if strategy.conditions:
            with st.expander("Scanner conditions"):
                st.markdown(
                    "\n".join(
                        f"- {condition}"
                        for condition in strategy.conditions
                    )
                )

        values = {
            param.key: param.build(
                param.label,
                f"{strategy.key}_{param.key}",
            )
            for param in strategy.params
        }

        def task():
            st.session_state[strategy.results_key] = strategy.run(
                **values
            )

            st.session_state.scanner_backtest_message = (
                f"{strategy.title} completed"
            )

        st.divider()

        with st.container():
            st.markdown(
                '<span class="btn-col"></span>',
                unsafe_allow_html=True,
            )

            action_button(
                strategy.button,
                task,
            )

    with results_col, st.container(border=True):
        render_results(strategy)


# --------------------------------------------------------------------------
# MAIN HANDLER
# --------------------------------------------------------------------------

def handle_playground_operations():

    style_selectbox()

    st.markdown(
        PAGE_STYLE,
        unsafe_allow_html=True,
    )

    # Single strategy, so there is no tab menu
    render_strategy(STRATEGIES[0])