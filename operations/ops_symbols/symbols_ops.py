# operations/ops_symbols/symbols_ops.py

from html import escape
import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from config.db_config import ASSET_CHOICE_MAP
from core.tokens import DARK, LIGHT
from services.equity.yahoo.yahoo_data_service import fetch_asset_data
from services.symbol.symbol_query_service import (
    get_asset_types,
    get_symbol_filter_options,
    get_symbol_page,
    get_symbol_summary,
    get_symbol_details,
)


# =========================================================
# PAGE STYLE
# =========================================================

PAGE_STYLE = """
<style>
.symbols-detail-title {
    color: var(--mi-text, #111827);
    font-size: 1.35rem;
    font-weight: 700;
    line-height: 1.25;
}

.symbols-detail-subtitle {
    color: var(--mi-text-secondary, #64748B);
    font-size: 0.9rem;
    margin-top: 0.15rem;
}

.symbols-section-title {
    color: var(--mi-text, #111827);
    font-size: 0.92rem;
    font-weight: 700;
    margin-top: 1rem;
    margin-bottom: 0.65rem;
    padding-bottom: 0.45rem;
    border-bottom: 1px solid var(--mi-border, #E4E7EC);
}

div[data-testid="stMetric"] {
    height: 100%;
    background: linear-gradient(145deg, var(--mi-surface, #FFFFFF), var(--mi-surface-alt, #F9FAFB));
    border: 1px solid var(--mi-border, #E4E7EC);
    border-radius: 12px;
    padding: 0.85rem 1rem;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.045);
}

div[data-testid="stMetricLabel"] p {
    color: var(--mi-text-secondary, #4B5563);
    font-size: 0.78rem;
}

div[data-testid="stMetricValue"] {
    font-size: 1.45rem;
    font-variant-numeric: tabular-nums;
}

@media (max-width: 720px) {
    .symbols-detail-title { font-size: 1.2rem; }
}
</style>
"""


# =========================================================
# DISPLAY CONFIGURATION
# =========================================================

PAGE_SIZE_OPTIONS = [25, 50, 100, 200]

DETAIL_SECTIONS = {
    "Classification": [
        ("Sector", "sectorDisp", "sector"),
        ("Industry", "industryDisp", "industry"),
    ],
    "Market Statistics": [
        ("Market Capitalization", "marketCap"),
        ("Beta", "beta"),
        ("52-Week High", "fiftyTwoWeekHigh"),
        ("52-Week Low", "fiftyTwoWeekLow"),
        ("All-Time High", "allTimeHigh"),
        ("All-Time Low", "allTimeLow"),
    ],
    "Valuation": [
        ("Trailing P/E", "trailingPE"),
        ("PEG Ratio", "pegRatio"),
        ("Book Value", "bookValue"),
        ("Price / Book", "priceToBook"),
        ("Trailing EPS", "trailingEps"),
    ],
    "Financial Health": [
        ("Current Ratio", "currentRatio"),
        ("Quick Ratio", "quickRatio"),
        ("Debt / Equity", "debtToEquity"),
    ],
    "Profitability": [
        ("Return on Equity", "returnOnEquity"),
        ("Gross Margin", "grossMargins"),
        ("EBITDA Margin", "ebitdaMargins"),
        ("Operating Margin", "operatingMargins"),
    ],
    "Growth & Cash Flow": [
        ("Revenue Growth", "revenueGrowth"),
        ("Revenue per Share", "revenuePerShare"),
        ("Free Cash Flow", "freeCashflow"),
        ("Operating Cash Flow", "operatingCashflow"),
    ],
    "Share Statistics": [
        ("Float Shares", "floatShares"),
        ("Shares Outstanding", "sharesOutstanding"),
        ("Implied Shares Outstanding", "impliedSharesOutstanding"),
    ],
}


# =========================================================
# FORMATTING HELPERS
# =========================================================

def is_missing(value) -> bool:
    if value is None:
        return True

    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def format_number(value, decimals=2):
    if is_missing(value):
        return "—"

    try:
        number = float(value)

        if not math.isfinite(number):
            return "—"

        return f"{number:,.{decimals}f}"

    except (TypeError, ValueError):
        return str(value)


def format_large_number(value):
    if is_missing(value):
        return "—"

    try:
        number = float(value)

        if not math.isfinite(number):
            return "—"

        absolute = abs(number)

        if absolute >= 1_000_000_000_000:
            return f"{number / 1_000_000_000_000:,.2f} T"

        if absolute >= 1_000_000_000:
            return f"{number / 1_000_000_000:,.2f} B"

        if absolute >= 1_000_000:
            return f"{number / 1_000_000:,.2f} M"

        if absolute >= 1_000:
            return f"{number / 1_000:,.2f} K"

        return f"{number:,.0f}"

    except (TypeError, ValueError):
        return str(value)


def format_percentage(value):
    if is_missing(value):
        return "—"

    try:
        return f"{float(value) * 100:,.2f}%"
    except (TypeError, ValueError):
        return str(value)


def display_detail_value(field, value):
    if is_missing(value):
        return "—"

    if field in {
        "marketCap",
        "freeCashflow",
        "operatingCashflow",
        "floatShares",
        "sharesOutstanding",
        "impliedSharesOutstanding",
    }:
        return format_large_number(value)

    if field in {
        "grossMargins",
        "ebitdaMargins",
        "operatingMargins",
        "revenueGrowth",
        "returnOnEquity",
    }:
        return format_percentage(value)

    return format_number(value)


def render_detail_section(title, fields, details):
    available = [
        (label, field)
        for item in fields
        for label, field in [item[:2]]
        if field in details and not is_missing(details.get(field))
    ]

    if not available:
        return

    st.markdown(
        f'<div class="symbols-section-title">{title}</div>',
        unsafe_allow_html=True,
    )

    for start in range(0, len(available), 2):
        pair = available[start:start + 2]
        columns = st.columns(2)

        for column, (label, field) in zip(columns, pair):
            with column:
                st.caption(label)
                st.markdown(
                    f"**{display_detail_value(field, details[field])}**"
                )


# =========================================================
# SYMBOL DIRECTORY TABLE
# =========================================================

def render_symbol_directory(records, key: str):
    if not records:
        st.info("No symbols match the selected filters.")
        return None

    df = pd.DataFrame(records)

    display_columns = [
        "symbol",
        "name",
        "exchange",
        "sector",
        "is_active",
        "is_future",
    ]

    df = df[display_columns].copy()

    df.rename(
        columns={
            "symbol": "Symbol",
            "name": "Company / Instrument",
            "exchange": "Exchange",
            "sector": "Sector",
            "is_active": "Active",
            "is_future": "Future",
        },
        inplace=True,
    )

    return st.dataframe(
        df,
        width="stretch",
        hide_index=True,
        height=460,
        alt="Filtered symbol directory",
        key=key,
        on_select="rerun",
        selection_mode="single-row",
        column_config={
            "Symbol": st.column_config.TextColumn(
                "Symbol",
                width="small",
                pinned=True,
            ),
            "Company / Instrument": st.column_config.TextColumn(
                "Company / Instrument",
                width="large",
            ),
            "Exchange": st.column_config.TextColumn(
                "Exchange",
                width="small",
            ),
            "Sector": st.column_config.TextColumn(
                "Sector",
                width="medium",
            ),
            "Active": st.column_config.CheckboxColumn(
                "Active",
                width="small",
            ),
            "Future": st.column_config.CheckboxColumn(
                "Future",
                width="small",
            ),
        },
    )


# =========================================================
# SYMBOL DETAIL PANEL
# =========================================================

def render_symbol_details(details):
    if not details:
        st.info("Select a symbol to view its information.")
        return

    st.markdown(
        '<div class="symbols-section-title">Identity</div>',
        unsafe_allow_html=True,
    )

    identity = [
        ("Exchange", details.get("exchange")),
        ("Series", details.get("series")),
        ("Symbol ID", details.get("symbol_id")),
    ]

    for start in range(0, len(identity), 2):
        pair = identity[start:start + 2]
        cols = st.columns(2)

        for col, (label, value) in zip(cols, pair):
            with col:
                st.caption(label)
                st.write(
                    "—" if is_missing(value) else str(value)
                )

    for section, fields in DETAIL_SECTIONS.items():
        render_detail_section(
            section,
            fields,
            details,
        )

    summary = details.get("longBusinessSummary")

    if not is_missing(summary):
        st.markdown(
            '<div class="symbols-section-title">Company Profile</div>',
            unsafe_allow_html=True,
        )

        with st.expander("Business Summary", expanded=False):
            st.write(summary)

    if not any(
        not is_missing(details.get(column))
        for column in (
            "industry",
            "sector",
            "marketCap",
            "trailingPE",
            "beta",
            "longBusinessSummary",
        )
    ):
        st.info(
            "Yahoo Finance information has not been populated "
            "for this symbol yet."
        )


def render_symbol_heading(details):
    symbol = details.get("symbol") or "Unknown"
    name = details.get("name") or "Company information unavailable"

    st.markdown(
        f'<div class="symbols-detail-title">{escape(str(symbol))}</div>'
        f'<div class="symbols-detail-subtitle">{escape(str(name))}</div>',
        unsafe_allow_html=True,
    )

    with st.container(horizontal=True, gap="small"):
        if details.get("is_active"):
            st.badge(
                "Active",
                icon=":material/check_circle:",
                color="green",
            )
        else:
            st.badge(
                "Inactive",
                icon=":material/block:",
                color="red",
            )

        if details.get("is_future"):
            st.badge(
                "Future",
                icon=":material/schedule:",
                color="orange",
            )
        else:
            st.badge(
                "Cash / Spot",
                icon=":material/show_chart:",
                color="blue",
            )


# =========================================================
# PRICE CHART DATA
# =========================================================

@st.cache_data(ttl="15m")
def _load_price_chart_data(
    symbol_id: int,
    asset_key: str,
    bars: int,
    timeframe: str,
) -> pd.DataFrame:
    return fetch_asset_data(
        symbol_id=symbol_id,
        asset_key=asset_key,
        days=bars,
        timeframe=timeframe,
    )


# =========================================================
# PRICE CHART BUILDER
# =========================================================

def _build_price_chart(
    data: pd.DataFrame,
    palette: dict[str, str],
) -> go.Figure:

    chart_data = data.copy().sort_values("date")

    for column in ("open", "high", "low", "close"):
        chart_data[column] = pd.to_numeric(
            chart_data[column],
            errors="coerce",
        )

    chart_data = chart_data.dropna(
        subset=["open", "high", "low", "close"]
    )

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        row_heights=[0.72, 0.28],
        vertical_spacing=0.06,
    )

    # -----------------------------------------------------
    # PRICE PANEL - CANDLESTICK
    # -----------------------------------------------------

    fig.add_trace(
        go.Candlestick(
            x=chart_data["date"],
            open=chart_data["open"],
            high=chart_data["high"],
            low=chart_data["low"],
            close=chart_data["close"],
            name="OHLC",
            increasing_line_color=palette["up"],
            increasing_fillcolor=palette["up"],
            decreasing_line_color=palette["down"],
            decreasing_fillcolor=palette["down"],
            showlegend=False,
        ),
        row=1,
        col=1,
    )

    # -----------------------------------------------------
    # PRICE PANEL - BOLLINGER BANDS
    # EMA 9 REMOVED
    # -----------------------------------------------------

    indicator_lines = (
        ("bb_upper", "Bollinger Upper", palette["muted"]),
        ("bb_middle", "Bollinger Middle", palette["text_2"]),
        ("bb_lower", "Bollinger Lower", palette["muted"]),
    )

    for column, label, color in indicator_lines:

        if column not in chart_data:
            continue

        values = pd.to_numeric(
            chart_data[column],
            errors="coerce",
        )

        if values.notna().any():
            fig.add_trace(
                go.Scatter(
                    x=chart_data["date"],
                    y=values,
                    mode="lines",
                    name=label,
                    line={
                        "color": color,
                        "width": 1.2,
                    },
                ),
                row=1,
                col=1,
            )

    # -----------------------------------------------------
    # RSI PANEL
    # RSI 9
    # EMA RSI 9,3
    # WMA RSI 9,21
    # -----------------------------------------------------

    rsi_lines = (
        ("rsi_9", "RSI 9", palette["accent"]),
        ("ema_rsi_9_3", "EMA RSI 9,3", palette["up"]),
        ("wma_rsi_9_21", "WMA RSI 9,21", palette["down"]),
    )

    rsi_data_available = False

    for column, label, color in rsi_lines:

        if column not in chart_data:
            continue

        values = pd.to_numeric(
            chart_data[column],
            errors="coerce",
        )

        if values.notna().any():

            rsi_data_available = True

            fig.add_trace(
                go.Scatter(
                    x=chart_data["date"],
                    y=values,
                    mode="lines",
                    name=label,
                    line={
                        "color": color,
                        "width": 1.5,
                    },
                    connectgaps=False,
                ),
                row=2,
                col=1,
            )

    # -----------------------------------------------------
    # RSI REFERENCE LEVELS
    # -----------------------------------------------------

    if rsi_data_available:

        for level in (30, 70):
            fig.add_hline(
                y=level,
                line_color=palette["border"],
                line_dash="dot",
                row=2,
                col=1,
            )

    # -----------------------------------------------------
    # CHART LAYOUT
    # -----------------------------------------------------

    fig.update_layout(
        height=540,
        margin={
            "l": 8,
            "r": 8,
            "t": 28,
            "b": 8,
        },
        paper_bgcolor=palette["surface"],
        plot_bgcolor=palette["surface"],
        font={
            "color": palette["text"],
            "family": "Inter, sans-serif",
            "size": 11,
        },
        hovermode="x unified",
        legend={
            "orientation": "h",
            "y": 1.04,
            "x": 0,
        },
        xaxis_rangeslider_visible=False,
    )

    # -----------------------------------------------------
    # PRICE AXIS
    # -----------------------------------------------------

    fig.update_yaxes(
        title_text="Price",
        gridcolor=palette["border"],
        zerolinecolor=palette["border"],
        row=1,
        col=1,
    )

    # -----------------------------------------------------
    # RSI AXIS
    # -----------------------------------------------------

    fig.update_yaxes(
        title_text="RSI",
        range=[0, 100],
        gridcolor=palette["border"],
        zerolinecolor=palette["border"],
        row=2,
        col=1,
    )

    fig.update_xaxes(
        gridcolor=palette["border"],
        row=2,
        col=1,
    )

    return fig


# =========================================================
# RENDER PRICE CHART
# =========================================================

def render_symbol_price_chart(
    symbol_id: int,
    asset_key: str,
    symbol: str,
    symbol_table: str,
) -> None:

    controls = st.columns(
        2,
        vertical_alignment="bottom",
    )

    with controls[0]:
        timeframe = st.segmented_control(
            "Interval",
            options=["1d", "1wk", "1mo"],
            default="1d",
            key=f"symbols_chart_interval_{symbol_table}",
        ) or "1d"

    with controls[1]:
        bars = st.selectbox(
            "History",
            options=[90, 180, 365],
            format_func=lambda value: f"{value} bars",
            key=f"symbols_chart_history_{symbol_table}",
        )

    with st.spinner("Loading stored price and indicator data..."):

        data = _load_price_chart_data(
            symbol_id=int(symbol_id),
            asset_key=asset_key,
            bars=bars,
            timeframe=timeframe,
        )

    if data.empty:
        st.info(
            "No stored price history is available "
            "for this symbol and interval."
        )
        return

    required_columns = {
        "date",
        "open",
        "high",
        "low",
        "close",
    }

    missing_columns = required_columns.difference(data.columns)

    if missing_columns:
        st.error(
            "Price chart data is missing required fields: "
            + ", ".join(sorted(missing_columns))
        )
        return

    chart_data = data.copy()

    for column in ("open", "high", "low", "close"):
        chart_data[column] = pd.to_numeric(
            chart_data[column],
            errors="coerce",
        )

    if chart_data.dropna(
        subset=["open", "high", "low", "close"]
    ).empty:

        st.info(
            "No valid OHLC observations are available "
            "for this symbol and interval."
        )
        return

    palette = (
        DARK
        if getattr(st.context.theme, "type", "light") == "dark"
        else LIGHT
    )

    st.plotly_chart(
        _build_price_chart(chart_data, palette),
        width="stretch",
        alt=(
            f"{symbol} OHLC prices with Bollinger Bands, "
            "RSI 9, EMA RSI 9,3 and WMA RSI 9,21"
        ),
    )

    st.caption(
        "Stored OHLC prices with available Bollinger Bands "
        "and RSI indicators (RSI 9, EMA RSI 9,3 and WMA RSI 9,21). "
        "Analytical data only; no investment recommendation."
    )


# =========================================================
# MAIN PAGE
# =========================================================

def handle_symbols_operations():

    st.markdown(
        PAGE_STYLE,
        unsafe_allow_html=True,
    )

    title_col, universe_col = st.columns(
        [3, 1.25],
        vertical_alignment="bottom",
    )

    with title_col:
        st.title("Symbol intelligence")
        st.caption(
            "Explore your market universe, company profiles, and price history."
        )

    asset_types = get_asset_types()

    asset_labels = {
        asset_key: label
        for label, asset_key in ASSET_CHOICE_MAP.items()
        if asset_key in asset_types
    }

    if not asset_labels:
        st.error("No supported asset types are configured.")
        return

    with universe_col:
        selected_asset = st.selectbox(
            "Market universe",
            options=list(asset_labels),
            format_func=lambda asset_key: asset_labels[asset_key],
            key="symbols_asset_type",
        )

    symbol_table = asset_types[selected_asset]

    # -----------------------------------------------------
    # SYMBOL SUMMARY
    # -----------------------------------------------------

    try:
        summary = get_symbol_summary(symbol_table)

    except Exception as exc:
        st.error(f"Unable to load symbol summary: {exc}")
        return

    metric_data = [
        ("Total symbols", summary["total"]),
        ("Active symbols", summary["active"]),
        ("Inactive symbols", summary["inactive"]),
        ("With company profile", summary["with_info"]),
    ]

    with st.container(horizontal=True, gap="small"):
        for label, value in metric_data:
            st.metric(
                label,
                f"{value:,}",
                border=True,
            )

    # -----------------------------------------------------
    # FILTER OPTIONS
    # -----------------------------------------------------

    try:
        filter_options = get_symbol_filter_options(symbol_table)

    except Exception as exc:
        st.error(f"Unable to load symbol filters: {exc}")
        return

    with st.container(border=True):

        st.markdown("#### Refine the directory")

        filter_col1, filter_col2, filter_col3, filter_col4, page_size_col = st.columns(
            [2.2, 1, 1.2, 1.2, 0.9],
            vertical_alignment="bottom",
        )

        with filter_col1:
            search = st.text_input(
                "Search symbols",
                placeholder="Ticker or company name",
                key="symbols_search",
            )

        with filter_col2:
            status = st.selectbox(
                "Status",
                ["All", "Active", "Inactive"],
                key="symbols_status",
            )

        with filter_col3:
            exchange_options = [
                "All",
                *filter_options["exchanges"],
            ]

            exchange = st.selectbox(
                "Exchange",
                exchange_options,
                key="symbols_exchange",
            )

        with filter_col4:
            sector_options = [
                "All",
                *filter_options["sectors"],
            ]

            sector = st.selectbox(
                "Sector",
                sector_options,
                key="symbols_sector",
            )

        with page_size_col:
            page_size = st.selectbox(
                "Rows per page",
                PAGE_SIZE_OPTIONS,
                index=1,
                key="symbols_page_size",
            )

    exchange_filter = (
        None if exchange == "All" else exchange
    )

    sector_filter = (
        None if sector == "All" else sector
    )

    # -----------------------------------------------------
    # PAGINATION STATE
    # -----------------------------------------------------

    filter_signature = (
        selected_asset,
        search,
        status,
        exchange_filter,
        sector_filter,
        page_size,
    )

    st.session_state.setdefault(
        "symbols_directory_generation",
        0,
    )

    if st.session_state.get(
        "symbols_filter_signature"
    ) != filter_signature:

        st.session_state.symbols_page = 1

        st.session_state.symbols_filter_signature = (
            filter_signature
        )

        st.session_state.symbols_directory_generation = (
            st.session_state.get(
                "symbols_directory_generation",
                0,
            ) + 1
        )

    current_page = st.session_state.get(
        "symbols_page",
        1,
    )

    # -----------------------------------------------------
    # LOAD SYMBOL PAGE
    # -----------------------------------------------------

    try:
        result = get_symbol_page(
            symbol_table=symbol_table,
            search=search,
            status=status,
            exchange=exchange_filter,
            sector=sector_filter,
            page=current_page,
            page_size=page_size,
        )

    except Exception as exc:
        st.error(f"Unable to load symbols: {exc}")
        return

    total_pages = result["total_pages"]

    if current_page > total_pages:
        st.session_state.symbols_page = total_pages
        st.rerun()

    records = result["records"]

    directory_key = (
        f"symbols_directory_{symbol_table}_"
        f'{st.session_state["symbols_directory_generation"]}_{current_page}'
    )

    # -----------------------------------------------------
    # SYMBOL DIRECTORY
    # -----------------------------------------------------

    with st.container(border=True):

        directory_title_col, count_col = st.columns([2, 1])

        with directory_title_col:
            st.subheader("Symbol directory")
            st.caption(
                "Select a row to load its profile and price data."
            )

        with count_col:
            st.markdown(
                f"**{result['total_records']:,} matching symbols**  \n"
                f"Page {result['page']} of {total_pages}"
            )

        selection = render_symbol_directory(
            records,
            key=directory_key,
        )

    selected_symbol_id = None

    selected_rows = (
        selection.selection.rows
        if selection is not None
        else []
    )

    if selected_rows:
        selected_row = selected_rows[0]

        if 0 <= selected_row < len(records):
            selected_symbol_id = records[selected_row]["symbol_id"]

    # -----------------------------------------------------
    # PAGINATION CONTROLS
    # -----------------------------------------------------

    previous_col, page_col, next_col = st.columns([1, 2, 1])

    with previous_col:
        if st.button(
            "Previous page",
            icon=":material/arrow_back:",
            disabled=current_page <= 1,
            width="stretch",
            key="symbols_previous",
        ):
            st.session_state.symbols_page = current_page - 1
            st.rerun()

    with page_col:
        st.markdown(
            f"<div style='text-align:center; padding-top:8px;'>"
            f"Page <b>{current_page}</b> of {total_pages}"
            "</div>",
            unsafe_allow_html=True,
        )

    with next_col:
        if st.button(
            "Next page",
            icon=":material/arrow_forward:",
            disabled=current_page >= total_pages,
            width="stretch",
            key="symbols_next",
        ):
            st.session_state.symbols_page = current_page + 1
            st.rerun()

    # -----------------------------------------------------
    # SELECTED SYMBOL
    # -----------------------------------------------------

    st.space("medium")
    st.subheader("Selected symbol")

    if selected_symbol_id is None:
        st.info(
            "Click a symbol row above to view its profile "
            "and price indicators."
        )
        return

    try:
        details = get_symbol_details(
            symbol_table=symbol_table,
            symbol_id=selected_symbol_id,
        )

    except Exception as exc:
        st.error(f"Unable to load symbol details: {exc}")
        return

    if not details:
        st.info("No details are available for the selected symbol.")
        return

    # -----------------------------------------------------
    # SYMBOL DETAIL VIEW
    # -----------------------------------------------------

    with st.container(border=True):

        heading_col, view_col = st.columns(
            [3, 1.5],
            vertical_alignment="center",
        )

        with heading_col:
            render_symbol_heading(details)

        with view_col:
            detail_view = st.segmented_control(
                "View",
                options=[
                    "Overview",
                    "Price & indicators",
                ],
                default="Overview",
                key=f"symbols_detail_view_{symbol_table}",
            )

        st.space("small")

        if detail_view == "Price & indicators":

            try:
                render_symbol_price_chart(
                    symbol_id=selected_symbol_id,
                    asset_key=selected_asset,
                    symbol=str(
                        details.get("symbol") or "Selected symbol"
                    ),
                    symbol_table=symbol_table,
                )

            except Exception as exc:
                st.error(
                    f"Unable to load price chart data: {exc}"
                )

        else:
            render_symbol_details(details)