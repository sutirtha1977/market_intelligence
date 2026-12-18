# operations/ops_scanners/scanner_ops.py

import html
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

import pandas as pd
import streamlit as st
from streamlit_option_menu import option_menu

from config.db_config import ASSET_CHOICE_MAP
from core.ui_helpers import action_button
from core.widgets import get_horizontal_internal_tab_styles

from services.scanners.weekly_buy.weekly_buy_entry_engine import weekly_buy_entry_engine
from services.scanners.momentum_buy.momentum_buy_entry_engine import momentum_buy_entry_engine
from services.scanners.future_sell.future_sell_entry_engine import future_sell_entry_engine
from services.scanners.chandelier_buy.chandelier_buy_entry_engine import chandelier_buy_entry_engine


# --------------------------------------------------------------------------
# STYLE
# --------------------------------------------------------------------------

PAGE_STYLE = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&display=swap');

:root {
    --sc-border: var(--mi-border, rgba(128, 128, 128, 0.22));
    --sc-muted: var(--mi-text-secondary, rgba(128, 128, 128, 0.95));
    --sc-soft: var(--mi-surface-alt, rgba(128, 128, 128, 0.08));
}

html, body, [class*="st-"], .stMarkdown, button, input {
    font-family: 'IBM Plex Sans', system-ui, -apple-system, 'Segoe UI', sans-serif;
}

/* Keep Streamlit's icon font, otherwise icon names render as overlapping text */
[data-testid="stIconMaterial"],
[data-testid="stExpander"] summary span[class*="material"],
span[class*="material-symbols"],
span[class*="material-icons"] {
    font-family: "Material Symbols Rounded", "Material Symbols Outlined", "Material Icons" !important;
}

.block-container { max-width: 1600px; }


/* ---------------------------------------------------------
   OPTIONS TOOLBAR
--------------------------------------------------------- */

.st-key-scanner_bar {
    border-top: 3px solid var(--sc-accent) !important;
    border-radius: 12px;
    background:
        linear-gradient(
            180deg,
            color-mix(in srgb, var(--sc-accent) 9%, var(--secondary-background-color)),
            var(--secondary-background-color) 80%
        );
}


/* ---------------------------------------------------------
   RUN BUTTON (accent colored, sits in the toolbar)
--------------------------------------------------------- */

[data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .btn-col)
    [data-testid="stElementContainer"],
[data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .btn-col)
    [data-testid="stButton"] {
    width: 100% !important;
}

[data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .btn-col)
    button:not([data-testid^="stNumberInputStep"]) {
    width: 100% !important;
    height: 2.5rem;
    justify-content: center;
    white-space: nowrap;
    font-weight: 600;
    color: #fff !important;
    border: none !important;
    border-radius: 10px;
    background: linear-gradient(
        135deg,
        var(--sc-accent),
        color-mix(in srgb, var(--sc-accent) 68%, #000)
    ) !important;
    box-shadow: 0 4px 14px color-mix(in srgb, var(--sc-accent) 35%, transparent);
    transition: transform 0.12s ease, box-shadow 0.12s ease;
}

[data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .btn-col)
    button:not([data-testid^="stNumberInputStep"]):hover {
    transform: translateY(-1px);
    box-shadow: 0 6px 18px color-mix(in srgb, var(--sc-accent) 45%, transparent);
}

[data-testid="stElementContainer"]:has(.btn-col) { display: none; }


/* ---------------------------------------------------------
   CONDITIONS
--------------------------------------------------------- */

.sc-about {
    color: var(--sc-muted);
    font-size: 0.85rem;
    margin-bottom: 0.6rem;
}

.sc-conditions {
    list-style: none;
    margin: 0;
    padding: 0;
    columns: 2;
    column-gap: 2rem;
}

.sc-conditions li {
    position: relative;
    break-inside: avoid;
    padding: 0.4rem 0 0.4rem 1.6rem;
    border-bottom: 1px dashed var(--sc-border);
    font-size: 0.82rem;
    line-height: 1.4;
}

.sc-conditions li::before {
    content: "✓";
    position: absolute;
    left: 0;
    top: 0.4rem;
    width: 1.05rem;
    height: 1.05rem;
    border-radius: 50%;
    font-size: 0.65rem;
    font-weight: 700;
    line-height: 1.05rem;
    text-align: center;
    color: #fff;
    background: var(--sc-accent);
}

@media (max-width: 900px) {
    .sc-conditions { columns: 1; }
}


/* ---------------------------------------------------------
   STAT TILES
--------------------------------------------------------- */

.sc-stats {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
    gap: 0.7rem;
    margin: 0.3rem 0 0.9rem 0;
}

.sc-stat {
    border: 1px solid var(--sc-border);
    border-top: 3px solid var(--sc-accent);
    border-radius: 10px;
    padding: 0.65rem 0.9rem;
    background: var(--secondary-background-color);
}

.sc-stat-label { color: var(--sc-muted); font-size: 0.76rem; font-weight: 500; }

.sc-stat-value {
    font-size: 1.4rem;
    font-weight: 700;
    letter-spacing: -0.01em;
    font-variant-numeric: tabular-nums;
}


/* ---------------------------------------------------------
   EMPTY STATE
--------------------------------------------------------- */

.sc-empty {
    text-align: center;
    padding: 3.2rem 1rem;
    border: 1px dashed color-mix(in srgb, var(--sc-accent) 45%, transparent);
    border-radius: 12px;
    background: color-mix(in srgb, var(--sc-accent) 6%, transparent);
}

.sc-empty-title { font-weight: 600; font-size: 1rem; margin-bottom: 0.25rem; }
.sc-empty-text  { color: var(--sc-muted); font-size: 0.86rem; }


/* ---------------------------------------------------------
   NATIVE WIDGETS
--------------------------------------------------------- */

div[data-testid="stDataFrame"] {
    border: 1px solid var(--sc-border);
    border-radius: 10px;
    overflow: hidden;
}

div[data-testid="stExpander"] {
    border-radius: 10px;
    border-color: var(--sc-border);
}
</style>
"""


def inject_css(accent: str) -> None:
    """
    Inject page CSS and the selected scanner's accent color.

    Uses st.html when available so the style block takes no space
    on the page (st.markdown leaves an empty gap).
    """

    css = PAGE_STYLE + f"<style>:root {{ --sc-accent: {accent}; }}</style>"

    if hasattr(st, "html"):
        st.html(css)
    else:
        st.markdown(css, unsafe_allow_html=True)


# --------------------------------------------------------------------------
# PARAMETERS
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Param:
    """Defines a scanner parameter and its Streamlit widget."""

    key: str
    label: str
    build: Callable[[str, str], Any]


def asset_param(weekly_only: bool = False) -> Param:
    """
    Create the asset selection parameter.

    Weekly scanner:
        Uses only the first ASSET_CHOICE_MAP option.

    Other scanners:
        Use all ASSET_CHOICE_MAP options.
    """

    def build(label: str, key: str):

        choices = (
            list(ASSET_CHOICE_MAP)[:1]
            if weekly_only
            else list(ASSET_CHOICE_MAP)
        )

        choice = st.selectbox(
            label,
            choices,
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


def lookback_param(default: int = 1) -> Param:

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


def scanner_params(weekly_only: bool = False) -> tuple[Param, ...]:
    """
    Return the parameter configuration for a scanner.

    Set weekly_only=True to restrict the asset selection
    to the first ASSET_CHOICE_MAP option.
    """

    return (
        asset_param(weekly_only=weekly_only),
        start_year_param(),
        lookback_param(),
    )


# --------------------------------------------------------------------------
# SCANNERS
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Scanner:

    key: str
    title: str
    icon: str
    description: str
    params: tuple[Param, ...]
    run: Callable[..., Any]
    button: str
    conditions: tuple[str, ...] = ()
    accent: str = "#2563EB"

    @property
    def results_key(self) -> str:
        return f"scanner_{self.key}_results"

    @property
    def ran_at_key(self) -> str:
        return f"scanner_{self.key}_ran_at"


SCANNERS = (

    # ------------------------------------------------------
    # WEEKLY SCANNER
    # ------------------------------------------------------

    Scanner(
        key="weekly",
        title="WEEKLY",
        icon="calendar-week",
        description="Weekly trend and relative strength setup.",
        params=scanner_params(weekly_only=True),
        run=weekly_buy_entry_engine,
        button="Run Weekly",
        accent="#2563EB",
        conditions=(
            "Relative Strength (RS) > 0",
            "Weekly Close > SMA(20)",
            "Weekly Low ≤ Lowest Low of Previous 4 Weeks",
            "SMA(20) is rising – Current SMA(20) > SMA(20) from 2 weeks ago",
            "Weekly Close ≥ Previous Week Close",
            "RSI(3) > RSI(9)",
            "RSI(9) > EMA(RSI(9), 3)",
            "EMA(RSI(9), 3) > WMA(RSI(9), 21)",
            "Weekly RSI(3) > 50",
            "Weekly Price Change < 10%",
        ),
    ),

    # ------------------------------------------------------
    # CHANDELIER BUY SCANNER
    # ------------------------------------------------------

    Scanner(
        key="chandelier_buy",
        title="CHANDELIER BUY",
        icon="graph-up-arrow",
        description=(
            "Weekly Bollinger Band breakout with "
            "Chandelier Exit Buy confirmation and bullish momentum filters."
        ),
        params=scanner_params(),
        run=chandelier_buy_entry_engine,
        button="Run Chandelier Buy",
        accent="#059669",
        conditions=(
            "Weekly Close > Weekly Bollinger Band Upper",
            "Chandelier Exit Buy Signal = TRUE",
            "RSI(3) > RSI(9)",
            "RSI(9) > EMA(RSI(9), 3)",
            "EMA(RSI(9), 3) > WMA(RSI(9), 21)",
            "OBV > OBV SMA(21)",
            "Market Cap > ₹500 Cr",
            "Weekly Price Change < 10%",
            "Weekly Close ≥ 100",
        ),
    ),

    # ------------------------------------------------------
    # MOMENTUM SCANNER
    # ------------------------------------------------------

    Scanner(
        key="momentum",
        title="MOMENTUM",
        icon="speedometer2",
        description="RSI-based momentum scanner.",
        params=scanner_params(),
        run=momentum_buy_entry_engine,
        button="Run Momentum",
        accent="#7C3AED",
        conditions=(
            "Previous Weekly Close ≤ Previous Weekly SMA(20)",
            "Current Weekly Close > Current Weekly SMA(20)",
            "RSI(3) > RSI(9)",
            "RSI(9) / EMA(RSI(9), 3) < 1.2",
            "EMA(RSI(9), 3) > WMA(RSI(9), 21)",
            "WMA(RSI(9), 21) between 30 and 50",
            "RSI(10) EMA(21) < 90",
            "Relative Strength (RS) > 0",
            "Relative Strength (RS) > Relative Strength Moving Average",
            "Relative Strength Moving Average is rising",
            "Weekly Close ≥ 100",
        ),
    ),

    # ------------------------------------------------------
    # FUTURE BREAKDOWN SCANNER
    # ------------------------------------------------------

    Scanner(
        key="future_sell",
        title="FUTURE SELL",
        icon="graph-down-arrow",
        description="Future Sell setup.",
        params=scanner_params(),
        run=future_sell_entry_engine,
        button="Run Future Sell",
        accent="#E11D48",
        conditions=(
            "Previous Weekly RSI(9) > Previous Weekly WMA(RSI(9), 21)",
            "Current Weekly RSI(9) < Current Weekly WMA(RSI(9), 21)",
            "Current Weekly WMA(RSI(9), 21) < Previous Weekly WMA(RSI(9), 21)",
            "Relative Strength (RS) < 0",
            "Weekly Close ≥ 100 (India equity only)",
        ),
    ),
)


# --------------------------------------------------------------------------
# SESSION STATE
# --------------------------------------------------------------------------

for _scanner in SCANNERS:
    st.session_state.setdefault(_scanner.results_key, None)
    st.session_state.setdefault(_scanner.ran_at_key, None)

st.session_state.setdefault("scanner_backtest_message", None)


# --------------------------------------------------------------------------
# RESULTS
# --------------------------------------------------------------------------

DATE_COLUMNS = ("signal_date", "Date")
SYMBOL_COLUMNS = ("symbol", "Symbol", "ticker", "Ticker", "Stock", "stock")


def _signals_frame(data: Any) -> pd.DataFrame | None:
    """
    Normalize scanner output into a DataFrame.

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

        table[date_col] = pd.to_datetime(
            table[date_col].astype(str).str.strip(),
            format="%d-%b-%Y",
            errors="coerce",
        )

        table = (
            table.sort_values(
                by=date_col,
                ascending=False,
                kind="stable",
            )
            .reset_index(drop=True)
        )

    return table, date_col


def _stat_tiles(tiles: list[tuple[str, str]]) -> str:
    cells = "".join(
        '<div class="sc-stat">'
        f'<div class="sc-stat-label">{html.escape(label)}</div>'
        f'<div class="sc-stat-value">{html.escape(value)}</div>'
        '</div>'
        for label, value in tiles
    )

    return f'<div class="sc-stats">{cells}</div>'


def _empty_state(title: str, text: str) -> None:
    st.markdown(
        '<div class="sc-empty">'
        f'<div class="sc-empty-title">{html.escape(title)}</div>'
        f'<div class="sc-empty-text">{html.escape(text)}</div>'
        '</div>',
        unsafe_allow_html=True,
    )


def render_results(scanner: Scanner) -> None:
    """
    Display scanner results with summary tiles and a dataframe.
    """

    data = st.session_state.get(scanner.results_key)

    if data is None:

        _empty_state(
            "No scan yet",
            f"Choose your options above and select {scanner.button} "
            "to see signals here.",
        )

        return

    df = _signals_frame(data)

    if not isinstance(df, pd.DataFrame) or df.empty:

        _empty_state(
            "No signals found",
            "The scan finished without matches. Try a different start "
            "year or a longer lookback.",
        )

        return

    try:

        table, date_col = _prepare_signals(df)

        # ---- Summary tiles ----
        tiles = [("Signals", f"{len(table):,}")]

        symbol_col = next(
            (col for col in SYMBOL_COLUMNS if col in table.columns),
            None,
        )

        if symbol_col:
            tiles.append(
                ("Unique symbols", f"{table[symbol_col].nunique():,}")
            )

        if date_col and table[date_col].notna().any():
            tiles.append(
                ("Latest signal", table[date_col].max().strftime("%d-%b-%Y"))
            )
            tiles.append(
                ("Earliest signal", table[date_col].min().strftime("%d-%b-%Y"))
            )

        ran_at = st.session_state.get(scanner.ran_at_key)

        if ran_at:
            tiles.append(("Last run", ran_at))

        st.markdown(_stat_tiles(tiles), unsafe_allow_html=True)

        # ---- Table ----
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
            alt=f"{scanner.key.title()} scanner signals",
        )

        # ---- Export ----
        st.download_button(
            "Download CSV",
            data=table.to_csv(index=False).encode("utf-8"),
            file_name=f"{scanner.key}_signals.csv",
            mime="text/csv",
            icon=":material/download:",
            key=f"{scanner.key}_download",
        )

    except Exception as e:

        st.error(f"Couldn't prepare the signals table: {e}")


# --------------------------------------------------------------------------
# PAGE
# --------------------------------------------------------------------------

def render_scanner(scanner: Scanner) -> None:
    """
    Options toolbar on top (parameters + run button),
    conditions below it, then full-width results.
    """

    # ------------------------------------------------------
    # OPTIONS TOOLBAR
    # ------------------------------------------------------

    with st.container(border=True, key="scanner_bar"):

        widths = [1.6, 1, 1, 1.4][: len(scanner.params)] + [1.3]

        columns = st.columns(
            widths,
            gap="medium",
            vertical_alignment="bottom",
        )

        values = {}

        for column, param in zip(columns, scanner.params):

            with column:
                values[param.key] = param.build(
                    param.label,
                    f"{scanner.key}_{param.key}",
                )

        def task():

            st.session_state[scanner.results_key] = scanner.run(
                **values
            )

            st.session_state[scanner.ran_at_key] = (
                datetime.now().strftime("%d-%b-%Y %H:%M")
            )

            st.session_state.scanner_backtest_message = (
                f"{scanner.title} completed"
            )

        with columns[-1]:

            st.markdown(
                '<span class="btn-col"></span>',
                unsafe_allow_html=True,
            )

            action_button(
                scanner.button,
                task,
            )

    # ------------------------------------------------------
    # CONDITIONS
    # ------------------------------------------------------

    if scanner.conditions:

        with st.expander(
            f"About this scanner ({len(scanner.conditions)} conditions)"
        ):

            items = "".join(
                f"<li>{html.escape(condition)}</li>"
                for condition in scanner.conditions
            )

            st.markdown(
                f'<div class="sc-about">{html.escape(scanner.description)}</div>'
                f'<ul class="sc-conditions">{items}</ul>',
                unsafe_allow_html=True,
            )

    # ------------------------------------------------------
    # RESULTS
    # ------------------------------------------------------

    with st.container(border=True):

        render_results(scanner)


# --------------------------------------------------------------------------
# MAIN HANDLER
# --------------------------------------------------------------------------

def handle_scanner_operations():

    # ------------------------------------------------------
    # SCANNER TABS
    # ------------------------------------------------------

    choice = option_menu(
        menu_title=None,
        options=[scanner.title for scanner in SCANNERS],
        icons=[scanner.icon for scanner in SCANNERS],
        menu_icon="clipboard-data",
        default_index=0,
        orientation="horizontal",
        styles=get_horizontal_internal_tab_styles(),
    )

    selected_scanner = next(
        scanner
        for scanner in SCANNERS
        if scanner.title == choice
    )

    inject_css(selected_scanner.accent)

    render_scanner(selected_scanner)


# --------------------------------------------------------------------------