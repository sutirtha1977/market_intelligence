# operations/ops_signals/signals_ops.py

import streamlit as st
import pandas as pd

from services.signals.signals_data_service import (
    fetch_scanner_signals_with_latest_data,
)

from config.db_config import ASSET_CHOICE_MAP


# =========================================================
# CONSTANTS
# =========================================================

POSITION_ABOVE = "Above Weekly High"
POSITION_WITHIN = "Within Weekly Range"
POSITION_BELOW = "Below Weekly Low"
POSITION_UNAVAILABLE = "Unavailable"

SMA_ABOVE = "Above Daily SMA 20"
SMA_BELOW = "Below Daily SMA 20"
SMA_UNAVAILABLE = "SMA Unavailable"

SMA_NOT_APPLICABLE = "Not Applicable"


PRICE_POSITIONS = [
    POSITION_ABOVE,
    POSITION_BELOW,
    POSITION_WITHIN,
    POSITION_UNAVAILABLE,
]

SMA_FILTER_POSITIONS = [
    "All",
    SMA_ABOVE,
    SMA_BELOW,
]


# =========================================================
# DISPLAY COLUMNS
# =========================================================

DISPLAY_COLUMNS = [

    "symbol_name",
    "signal_date",
    "timeframe",

    "daily_close",

    "signal_week_high",
    "signal_week_low",

    "price_position",
    "daily_sma_position",

    "daily_sma_20",
    "weekly_sma_20",

    "distance_from_week_high_pct",
    "distance_from_week_low_pct",

    "pct_price_change",
    "associated_index",

]


# =========================================================
# SCANNER DISPLAY MAPPING
# =========================================================

SCANNER_DISPLAY_MAP = {
    "weekly": "Weekly",
    "momentum": "Momentum",
    "future_breakdown": "Future Breakdown",
}


def _get_scanner_display_name(scanner_type):

    return SCANNER_DISPLAY_MAP.get(
        str(scanner_type).lower(),
        scanner_type
    )


def _get_asset_display_name(asset_type):

    reverse_map = {
        table_name: display_name
        for display_name, table_name in ASSET_CHOICE_MAP.items()
    }

    return reverse_map.get(
        asset_type,
        asset_type
    )


# =========================================================
# STYLING
# =========================================================

# Colour per price position / KPI card (background, text, accent)
POSITION_COLORS = {
    POSITION_ABOVE:       ("#D1FAE5", "#047857", "#059669"),   # green
    POSITION_WITHIN:      ("#E0E7FF", "#4338CA", "#4F46E5"),   # indigo
    POSITION_BELOW:       ("#FEE2E2", "#B91C1C", "#DC2626"),   # red
    POSITION_UNAVAILABLE: ("#F1F5F9", "#64748B", "#64748B"),   # slate
}

SMA_COLORS = {
    SMA_ABOVE:       ("#D1FAE5", "#047857"),
    SMA_BELOW:       ("#FEE2E2", "#B91C1C"),
    SMA_UNAVAILABLE: ("#F1F5F9", "#64748B"),
}

PAGE_STYLE = """
<style>
:root {
    --ink: #0F172A;
    --muted: #64748B;
    --line: #E5E7EB;
    --brand: #4F46E5;
    --brand-2: #7C3AED;
}

/* ---------- section headings ---------- */
.sec-title {
    display: flex; align-items: center; gap: 12px;
    margin: 1.4rem 0 .8rem;
}
.sec-title .bar {
    width: 5px; height: 26px; border-radius: 4px;
    background: linear-gradient(180deg, var(--brand), var(--brand-2));
}
.sec-title .text {
    font-size: 1.3rem; font-weight: 800; color: var(--ink); letter-spacing: .2px;
}
.sec-title .count {
    margin-left: auto;
    padding: 4px 14px; border-radius: 999px;
    font-size: .9rem; font-weight: 700;
    background: #EEF2FF; color: var(--brand);
}

/* ---------- filter card ---------- */
.st-key-filter_card {
    padding: 1rem 1.25rem .6rem;
    background: linear-gradient(180deg, #FFFFFF 0%, #F8FAFC 100%);
    border: 1px solid var(--line);
    border-radius: 16px;
    box-shadow: 0 6px 20px rgba(79, 70, 229, .07);
}

/* ---------- KPI cards ---------- */
.kpi-row {
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    gap: 14px;
}
.kpi {
    padding: 14px 16px;
    background: #FFFFFF;
    border: 1px solid var(--line);
    border-top: 4px solid var(--k);
    border-radius: 14px;
    box-shadow: 0 4px 14px rgba(15, 23, 42, .06);
}
.kpi-label {
    font-size: .85rem; font-weight: 600;
    letter-spacing: .5px; text-transform: uppercase;
    color: var(--muted);
}
.kpi-value {
    margin-top: 4px;
    font-size: 2rem; font-weight: 800; line-height: 1.15;
    color: var(--k);
}
.kpi-sub { margin-top: 2px; font-size: .85rem; color: var(--muted); }
.kpi-bar {
    margin-top: 10px; height: 6px;
    background: #E2E8F0; border-radius: 999px; overflow: hidden;
}
.kpi-bar > span { display: block; height: 100%; border-radius: 999px; background: var(--k); }

/* ---------- showing line ---------- */
.showing {
    margin: 12px 0 0;
    font-size: .95rem; color: var(--muted);
}
.showing b { color: var(--ink); }

/* ---------- controls ---------- */
label[data-testid="stWidgetLabel"] p {
    font-size: .9rem !important; font-weight: 600; color: #334155;
}
div[data-baseweb="select"] > div {
    min-height: 42px;
    border-radius: 10px !important;
    border-color: var(--line) !important;
    background: #FFFFFF !important;
    font-size: .95rem;
}
div[data-baseweb="select"] > div:hover { border-color: var(--brand) !important; }
div[data-baseweb="select"] > div:focus-within {
    border-color: var(--brand) !important;
    box-shadow: 0 0 0 3px rgba(79, 70, 229, .18);
}

/* ---------- table / alerts ---------- */
[data-testid="stDataFrame"] {
    border: 1px solid var(--line);
    border-radius: 14px;
    overflow: hidden;
    box-shadow: 0 6px 20px rgba(15, 23, 42, .06);
}
[data-testid="stAlert"] { border-radius: 12px; font-size: 1rem; }
</style>
"""


def _section_title(text: str, count=None) -> None:

    badge = (
        f'<span class="count">{count:,}</span>'
        if count is not None
        else ""
    )

    st.markdown(
        f'<div class="sec-title"><span class="bar"></span>'
        f'<span class="text">{text}</span>{badge}</div>',
        unsafe_allow_html=True,
    )


def _position_style(value):

    colors = POSITION_COLORS.get(value)

    if not colors:
        return ""

    return (
        f"background-color: {colors[0]}; color: {colors[1]}; "
        "font-weight: 600;"
    )


def _sma_style(value):

    colors = SMA_COLORS.get(value)

    if not colors:
        return "color: #94A3B8;"

    return (
        f"background-color: {colors[0]}; color: {colors[1]}; "
        "font-weight: 600;"
    )


def _signed_style(value):

    if pd.isna(value):
        return ""

    if value > 0:
        return "color: #059669; font-weight: 600;"

    if value < 0:
        return "color: #DC2626; font-weight: 600;"

    return ""


def _style_table(display_df):
    """Colour-code positions and signed percentages.

    Falls back to the plain DataFrame for very large tables or if the
    installed pandas cannot style it.
    """

    if display_df.size > 250_000:
        return display_df

    try:

        styler = display_df.style

        # pandas >= 2.1 renamed Styler.applymap -> Styler.map
        apply_cells = getattr(styler, "map", None) or styler.applymap

        apply_cells(_position_style, subset=["price_position"])
        apply_cells(_sma_style, subset=["daily_sma_position"])
        apply_cells(
            _signed_style,
            subset=[
                "distance_from_week_high_pct",
                "distance_from_week_low_pct",
                "pct_price_change",
            ]
        )

        return styler

    except Exception:

        return display_df


# =========================================================
# CACHED DATA LOADER
# =========================================================

@st.cache_data(
    ttl=300,
    show_spinner=False
)
def _load_scanner_signals():

    return fetch_scanner_signals_with_latest_data()


# =========================================================
# FILTER HELPERS
# =========================================================

def _filter_options(df, column):

    if column not in df.columns:
        return ["All"]

    values = (
        df[column]
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )

    return (
        ["All"]
        + sorted(
            values,
            reverse=(column == "signal_year")
        )
    )


def _apply_filter(
    df,
    column,
    selected
):

    if selected != "All":

        df = df[
            df[column].astype(str) == selected
        ]

    return df


# =========================================================
# NORMALIZE AND VALIDATE CLASSIFICATION DATA
# =========================================================

def _prepare_signal_data(df):

    if df.empty:
        return df

    df = df.copy()

    # -----------------------------------------------------
    # NORMALIZE SIGNAL DATE
    # -----------------------------------------------------

    df["signal_date"] = pd.to_datetime(
        df["signal_date"],
        errors="coerce"
    )

    # -----------------------------------------------------
    # SIGNAL YEAR
    # -----------------------------------------------------

    df["signal_year"] = (
        df["signal_date"]
        .dt.year
        .astype("Int64")
    )

    # -----------------------------------------------------
    # ENSURE REQUIRED NUMERIC COLUMNS
    # -----------------------------------------------------

    numeric_columns = [

        "daily_close",
        "signal_week_high",
        "signal_week_low",

        "daily_sma_20",
        "weekly_sma_20",

        "pct_price_change",

        "distance_from_week_high_pct",
        "distance_from_week_low_pct",

    ]

    for column in numeric_columns:

        if column not in df.columns:
            df[column] = pd.NA

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    # -----------------------------------------------------
    # VALIDATE PRICE POSITION
    #
    # Compare current daily close against stored
    # signal-week high and low.
    # -----------------------------------------------------

    close = df["daily_close"]

    week_high = df["signal_week_high"]

    week_low = df["signal_week_low"]

    valid_range = (
        close.notna()
        & week_high.notna()
        & week_low.notna()
        & (week_high >= week_low)
    )

    df["price_position"] = POSITION_UNAVAILABLE

    # Above Weekly High

    df.loc[
        valid_range & (close > week_high),
        "price_position"
    ] = POSITION_ABOVE

    # Below Weekly Low

    df.loc[
        valid_range & (close < week_low),
        "price_position"
    ] = POSITION_BELOW

    # Within Weekly Range

    df.loc[
        valid_range
        & (close >= week_low)
        & (close <= week_high),
        "price_position"
    ] = POSITION_WITHIN

    # -----------------------------------------------------
    # DAILY SMA POSITION
    #
    # Only applicable when price is within weekly range.
    #
    # Daily Close >= Daily SMA 20:
    #     Above Daily SMA 20
    #
    # Daily Close < Daily SMA 20:
    #     Below Daily SMA 20
    # -----------------------------------------------------

    df["daily_sma_position"] = SMA_NOT_APPLICABLE

    within_range = (
        df["price_position"] == POSITION_WITHIN
    )

    df.loc[
        within_range,
        "daily_sma_position"
    ] = SMA_UNAVAILABLE

    valid_sma = (
        within_range
        & close.notna()
        & df["daily_sma_20"].notna()
    )

    # Above Daily SMA 20

    df.loc[
        valid_sma & (close >= df["daily_sma_20"]),
        "daily_sma_position"
    ] = SMA_ABOVE

    # Below Daily SMA 20

    df.loc[
        valid_sma & (close < df["daily_sma_20"]),
        "daily_sma_position"
    ] = SMA_BELOW

    # -----------------------------------------------------
    # DISTANCE FROM SIGNAL WEEK HIGH
    # -----------------------------------------------------

    df["distance_from_week_high_pct"] = (
        (close - week_high)
        .div(
            week_high.where(week_high != 0)
        )
        .mul(100)
        .round(2)
    )

    # -----------------------------------------------------
    # DISTANCE FROM SIGNAL WEEK LOW
    # -----------------------------------------------------

    df["distance_from_week_low_pct"] = (
        (close - week_low)
        .div(
            week_low.where(week_low != 0)
        )
        .mul(100)
        .round(2)
    )

    # -----------------------------------------------------
    # NORMALIZE OPTIONAL DISPLAY COLUMNS
    # -----------------------------------------------------

    optional_columns = [

        "symbol_name",
        "timeframe",
        "asset_type",
        "scanner_type",
        "associated_index",

    ]

    for column in optional_columns:

        if column not in df.columns:
            df[column] = "Unknown"

    # -----------------------------------------------------
    # SYMBOL NAME
    # -----------------------------------------------------

    df["symbol_name"] = (
        df["symbol_name"]
        .fillna("Unknown")
        .astype(str)
    )

    # -----------------------------------------------------
    # ASSET TYPE DISPLAY NAME
    # -----------------------------------------------------

    df["asset_type"] = (
        df["asset_type"]
        .fillna("Unknown")
        .astype(str)
        .map(_get_asset_display_name)
    )

    # -----------------------------------------------------
    # SCANNER TYPE DISPLAY NAME
    # -----------------------------------------------------

    df["scanner_type"] = (
        df["scanner_type"]
        .fillna("Unknown")
        .astype(str)
        .map(_get_scanner_display_name)
    )

    return df


# =========================================================
# SUMMARY METRICS
# =========================================================

def _display_summary(df):

    total = len(df)

    above = int((
        df["price_position"] == POSITION_ABOVE
    ).sum())

    within = int((
        df["price_position"] == POSITION_WITHIN
    ).sum())

    below = int((
        df["price_position"] == POSITION_BELOW
    ).sum())

    unavailable = int((
        df["price_position"] == POSITION_UNAVAILABLE
    ).sum())

    def share(count):
        return (100 * count / total) if total else 0

    def card(label, value, accent, sub=None, bar=None):

        sub_html = f'<div class="kpi-sub">{sub}</div>' if sub else ""

        bar_html = (
            f'<div class="kpi-bar"><span style="width:{bar:.0f}%"></span></div>'
            if bar is not None
            else ""
        )

        return (
            f'<div class="kpi" style="--k:{accent};">'
            f'<div class="kpi-label">{label}</div>'
            f'<div class="kpi-value">{value:,}</div>'
            f'{sub_html}{bar_html}'
            '</div>'
        )

    cards = [
        card("Total Signals", total, "#2563EB",
             sub="In current selection", bar=100 if total else 0),
        card("Above Week High", above,
             POSITION_COLORS[POSITION_ABOVE][2],
             sub=f"{share(above):.1f}% of selection", bar=share(above)),
        card("Within Range", within,
             POSITION_COLORS[POSITION_WITHIN][2],
             sub=f"{share(within):.1f}% of selection", bar=share(within)),
        card("Below Week Low", below,
             POSITION_COLORS[POSITION_BELOW][2],
             sub=f"{share(below):.1f}% of selection", bar=share(below)),
        card("Unavailable", unavailable,
             POSITION_COLORS[POSITION_UNAVAILABLE][2],
             sub=f"{share(unavailable):.1f}% of selection", bar=share(unavailable)),
    ]

    st.markdown(
        '<div class="kpi-row">' + "".join(cards) + "</div>",
        unsafe_allow_html=True,
    )


# =========================================================
# SIGNAL TABLE
# =========================================================

def _display_signal_table(df):

    if df.empty:

        st.info("No signals available.")

        return

    display_df = df.copy()

    # -----------------------------------------------------
    # DATE FORMATTING
    # -----------------------------------------------------

    display_df["signal_date"] = (
        pd.to_datetime(
            display_df["signal_date"],
            errors="coerce"
        )
        .dt.date
    )

    # -----------------------------------------------------
    # SELECT DISPLAY COLUMNS
    # -----------------------------------------------------

    display_df = display_df.reindex(
        columns=DISPLAY_COLUMNS
    )

    # -----------------------------------------------------
    # SORT
    # -----------------------------------------------------

    display_df = display_df.sort_values(
        by=[
            "signal_date",
            "symbol_name"
        ],
        ascending=[
            False,
            True
        ],
        na_position="last"
    )

    # -----------------------------------------------------
    # DISPLAY
    # -----------------------------------------------------

    st.dataframe(

        _style_table(display_df),

        width="stretch",

        hide_index=True,

        column_config={

            "symbol_name": st.column_config.TextColumn(
                "Symbol",
                width="medium"
            ),

            "signal_date": st.column_config.DateColumn(
                "Signal Date",
                format="YYYY-MM-DD"
            ),

            "timeframe": st.column_config.TextColumn(
                "Timeframe",
                width="small"
            ),

            "daily_close": st.column_config.NumberColumn(
                "Daily Close",
                format="%.2f"
            ),

            "signal_week_high": st.column_config.NumberColumn(
                "Signal Week High",
                format="%.2f"
            ),

            "signal_week_low": st.column_config.NumberColumn(
                "Signal Week Low",
                format="%.2f"
            ),

            "price_position": st.column_config.TextColumn(
                "Price Position",
                width="medium"
            ),

            "daily_sma_position": st.column_config.TextColumn(
                "Daily SMA Position",
                width="medium"
            ),

            "daily_sma_20": st.column_config.NumberColumn(
                "Daily SMA 20",
                format="%.2f"
            ),

            "weekly_sma_20": st.column_config.NumberColumn(
                "Weekly SMA 20",
                format="%.2f"
            ),

            "distance_from_week_high_pct": (
                st.column_config.NumberColumn(
                    "Dist. Week High %",
                    format="%.2f%%"
                )
            ),

            "distance_from_week_low_pct": (
                st.column_config.NumberColumn(
                    "Dist. Week Low %",
                    format="%.2f%%"
                )
            ),

            "pct_price_change": st.column_config.NumberColumn(
                "Signal % Change",
                format="%.2f%%"
            ),

            "associated_index": st.column_config.TextColumn(
                "Associated Index"
            ),

        }

    )


# =========================================================
# MAIN DISPLAY FUNCTION
# =========================================================

def handle_signals_operations():

    st.markdown(PAGE_STYLE, unsafe_allow_html=True)

    # -----------------------------------------------------
    # LOAD DATA
    # -----------------------------------------------------

    try:

        with st.spinner("Loading scanner signals..."):

            df = _load_scanner_signals()

        if df.empty:

            st.info("No scanner signals found.")

            return

        # -------------------------------------------------
        # PREPARE DATA
        # -------------------------------------------------

        df = _prepare_signal_data(df)

        # -------------------------------------------------
        # SELECTION CRITERIA
        # -------------------------------------------------

        _section_title("Selection Criteria")

        with st.container(key="filter_card"):

            c1, c2, c3, c4, c5 = st.columns(5)

            # ---------------------------------------------
            # YEAR
            # ---------------------------------------------

            with c1:

                selected_year = st.selectbox(
                    "Signal Year",
                    _filter_options(
                        df,
                        "signal_year"
                    ),
                    key="signal_year_filter"
                )

            # ---------------------------------------------
            # ASSET TYPE
            # ---------------------------------------------

            with c2:

                selected_asset = st.selectbox(
                    "Asset Type",
                    _filter_options(
                        df,
                        "asset_type"
                    ),
                    key="signal_asset_filter"
                )

            # ---------------------------------------------
            # SCANNER TYPE
            # ---------------------------------------------

            with c3:

                selected_scanner = st.selectbox(
                    "Scanner Type",
                    _filter_options(
                        df,
                        "scanner_type"
                    ),
                    key="signal_scanner_filter"
                )

            # ---------------------------------------------
            # CURRENT PRICE POSITION
            # ---------------------------------------------

            with c4:

                selected_position = st.selectbox(
                    "Current Price Position",
                    ["All"] + PRICE_POSITIONS,
                    key="signal_position_filter"
                )

            # ---------------------------------------------
            # DAILY SMA 20 POSITION
            #
            # Visible only when Within Weekly Range
            # is selected.
            # ---------------------------------------------

            selected_sma_position = "All"

            if selected_position == POSITION_WITHIN:

                with c5:

                    selected_sma_position = st.selectbox(
                        "Daily SMA 20 Position",
                        SMA_FILTER_POSITIONS,
                        key="signal_sma_position_filter"
                    )

        # -------------------------------------------------
        # APPLY FILTERS
        # -------------------------------------------------

        filtered_df = df.copy()

        # Year

        filtered_df = _apply_filter(
            filtered_df,
            "signal_year",
            selected_year
        )

        # Asset Type

        filtered_df = _apply_filter(
            filtered_df,
            "asset_type",
            selected_asset
        )

        # Scanner Type

        filtered_df = _apply_filter(
            filtered_df,
            "scanner_type",
            selected_scanner
        )

        # Current Price Position

        filtered_df = _apply_filter(
            filtered_df,
            "price_position",
            selected_position
        )

        # Daily SMA 20 Position

        if (
            selected_position == POSITION_WITHIN
            and selected_sma_position != "All"
        ):

            filtered_df = _apply_filter(
                filtered_df,
                "daily_sma_position",
                selected_sma_position
            )

        # -------------------------------------------------
        # SORT FILTERED DATA
        # -------------------------------------------------

        filtered_df = filtered_df.sort_values(
            by=[
                "signal_date",
                "symbol_name"
            ],
            ascending=[
                False,
                True
            ],
            na_position="last"
        ).reset_index(drop=True)

        # -------------------------------------------------
        # SIGNAL OVERVIEW
        #
        # Initial page load:
        # All filters are All.
        # Show overview for all signals.
        #
        # After selecting filters:
        # Show overview for matching signals.
        # -------------------------------------------------

        _section_title("Signal Overview")

        _display_summary(filtered_df)

        st.markdown(
            f'<div class="showing">Showing <b>{len(filtered_df):,}</b> signals '
            f'out of <b>{len(df):,}</b> total signals</div>',
            unsafe_allow_html=True,
        )

        # -------------------------------------------------
        # CHECK ACTIVE FILTERS
        # -------------------------------------------------

        has_active_filter = (

            selected_year != "All"

            or selected_asset != "All"

            or selected_scanner != "All"

            or selected_position != "All"

            or selected_sma_position != "All"

        )

        # -------------------------------------------------
        # SIGNAL LIST
        #
        # No data displayed on initial page load.
        #
        # Once any filter is selected, display all
        # matching signals in a single flat table.
        #
        # No nested expanders or hierarchy.
        # -------------------------------------------------

        if has_active_filter:

            _section_title("Signals", count=len(filtered_df))

            _display_signal_table(
                filtered_df
            )

    except Exception as e:

        st.error(
            f"Unable to load scanner signals: {e}"
        )

        from config.logger import log

        log(
            f"Scanner Signals Display Error: {e}"
        )