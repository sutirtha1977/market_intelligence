#operations/ops_symbols/symbols_ops.py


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
.symbols-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 1rem;
}

.symbols-subtitle {
    color: var(--mi-text-secondary, #64748B);
    font-size: 0.88rem;
    margin-top: -0.45rem;
    margin-bottom: 1.2rem;
}

.symbols-panel {
    background: var(--mi-surface, var(--secondary-background-color));
    border: 1px solid var(--mi-border, rgba(128, 128, 128, 0.18));
    border-radius: 14px;
    padding: 1rem;
    margin-bottom: 0.8rem;
}

.symbols-detail-title {
    font-size: 1.2rem;
    font-weight: 700;
    margin-bottom: 0.15rem;
}

.symbols-detail-subtitle {
    color: var(--mi-text-secondary, #64748B);
    font-size: 0.85rem;
}

.symbols-section-title {
    font-size: 0.95rem;
    font-weight: 700;
    margin-top: 0.9rem;
    margin-bottom: 0.5rem;
    padding-bottom: 0.35rem;
    border-bottom: 1px solid var(--mi-border, rgba(128, 128, 128, 0.2));
}

div[data-testid="stMetric"] {
    background: var(--mi-surface, var(--secondary-background-color));
    border: 1px solid var(--mi-border, rgba(128, 128, 128, 0.15));
    border-radius: 12px;
    padding: 0.8rem;
}

div[data-testid="stMetricLabel"] {
    font-size: 0.78rem;
}

div[data-testid="stMetricValue"] {
    font-size: 1.45rem;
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

def render_symbol_directory(records):
    if not records:
        st.info("No symbols match the selected filters.")
        return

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

    st.dataframe(
        df,
        width="stretch",
        hide_index=True,
        height=490,
        alt="Filtered symbol directory",
        column_config={
            "Symbol": st.column_config.TextColumn(
                "Symbol",
                width="small",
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

    symbol = details.get("symbol") or "Unknown"
    name = details.get("name") or "Company information unavailable"

    st.markdown(
        f'<div class="symbols-detail-title">{symbol}</div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        f'<div class="symbols-detail-subtitle">{name}</div>',
        unsafe_allow_html=True,
    )

    st.write("")

    status_col, future_col = st.columns(2)

    with status_col:
        if details.get("is_active"):
            st.success("Active")
        else:
            st.warning("Inactive")

    with future_col:
        if details.get("is_future"):
            st.info("Future")
        else:
            st.caption("Cash / Spot")

    st.markdown('<div class="symbols-section-title">Identity</div>',
                unsafe_allow_html=True)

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


def _build_price_chart(
    data: pd.DataFrame,
    palette: dict[str, str],
) -> go.Figure:
    chart_data = data.copy().sort_values("date")
    for column in ("open", "high", "low", "close"):
        chart_data[column] = pd.to_numeric(chart_data[column], errors="coerce")
    chart_data = chart_data.dropna(subset=["open", "high", "low", "close"])

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        row_heights=[0.72, 0.28],
        vertical_spacing=0.06,
    )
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

    indicator_lines = (
        ("ema_9", "EMA 9", palette["accent"]),
        ("bb_upper", "Bollinger upper", palette["muted"]),
        ("bb_middle", "Bollinger middle", palette["text_2"]),
        ("bb_lower", "Bollinger lower", palette["muted"]),
    )
    for column, label, color in indicator_lines:
        if column in chart_data:
            values = pd.to_numeric(chart_data[column], errors="coerce")
            if values.notna().any():
                fig.add_trace(
                    go.Scatter(
                        x=chart_data["date"],
                        y=values,
                        mode="lines",
                        name=label,
                        line={"color": color, "width": 1.2},
                    ),
                    row=1,
                    col=1,
                )

    if "rsi_9" in chart_data:
        rsi = pd.to_numeric(chart_data["rsi_9"], errors="coerce")
        if rsi.notna().any():
            fig.add_trace(
                go.Scatter(
                    x=chart_data["date"],
                    y=rsi,
                    mode="lines",
                    name="RSI 9",
                    line={"color": palette["accent"], "width": 1.5},
                ),
                row=2,
                col=1,
            )
            for level in (30, 70):
                fig.add_hline(
                    y=level,
                    line_color=palette["border"],
                    line_dash="dot",
                    row=2,
                    col=1,
                )

    fig.update_layout(
        height=540,
        margin={"l": 8, "r": 8, "t": 28, "b": 8},
        paper_bgcolor=palette["surface"],
        plot_bgcolor=palette["surface"],
        font={"color": palette["text"], "family": "Inter, sans-serif", "size": 11},
        hovermode="x unified",
        legend={"orientation": "h", "y": 1.04, "x": 0},
        xaxis_rangeslider_visible=False,
    )
    fig.update_yaxes(
        title_text="Price",
        gridcolor=palette["border"],
        zerolinecolor=palette["border"],
        row=1,
        col=1,
    )
    fig.update_yaxes(
        title_text="RSI",
        range=[0, 100],
        gridcolor=palette["border"],
        zerolinecolor=palette["border"],
        row=2,
        col=1,
    )
    fig.update_xaxes(gridcolor=palette["border"], row=2, col=1)
    return fig


def render_symbol_price_chart(
    symbol_id: int,
    asset_key: str,
    symbol: str,
    symbol_table: str,
) -> None:
    controls = st.columns(2, vertical_alignment="bottom")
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
        st.info("No stored price history is available for this symbol and interval.")
        return

    required_columns = {"date", "open", "high", "low", "close"}
    missing_columns = required_columns.difference(data.columns)
    if missing_columns:
        st.error(
            "Price chart data is missing required fields: "
            + ", ".join(sorted(missing_columns))
        )
        return

    chart_data = data.copy()
    for column in ("open", "high", "low", "close"):
        chart_data[column] = pd.to_numeric(chart_data[column], errors="coerce")
    if chart_data.dropna(subset=["open", "high", "low", "close"]).empty:
        st.info("No valid OHLC observations are available for this symbol and interval.")
        return

    palette = DARK if getattr(st.context.theme, "type", "light") == "dark" else LIGHT
    st.plotly_chart(
        _build_price_chart(chart_data, palette),
        width="stretch",
        alt=f"{symbol} OHLC prices with available technical indicators",
    )
    st.caption(
        "Stored OHLC prices with available EMA, Bollinger Bands and RSI indicators. "
        "Analytical data only; no investment recommendation."
    )


# =========================================================
# MAIN PAGE
# =========================================================

def handle_symbols_operations():

    st.markdown(PAGE_STYLE, unsafe_allow_html=True)

    st.title("Symbols")
    st.markdown(
        '<div class="symbols-subtitle">'
        'Browse and inspect symbols across your configured markets.'
        '</div>',
        unsafe_allow_html=True,
    )

    # -----------------------------------------------------
    # ASSET TYPE
    # -----------------------------------------------------

    asset_types = get_asset_types()
    asset_labels = {
        asset_key: label
        for label, asset_key in ASSET_CHOICE_MAP.items()
        if asset_key in asset_types
    }

    if not asset_labels:
        st.error("No supported asset types are configured.")
        return

    selected_asset = st.selectbox(
        "Asset type",
        options=list(asset_labels),
        format_func=lambda asset_key: asset_labels[asset_key],
        key="symbols_asset_type",
    )

    symbol_table = asset_types[selected_asset]

    # -----------------------------------------------------
    # SUMMARY METRICS
    # -----------------------------------------------------

    try:
        summary = get_symbol_summary(symbol_table)

    except Exception as exc:
        st.error(f"Unable to load symbol summary: {exc}")
        return

    metric_columns = st.columns(4)

    metric_data = [
        ("Total Symbols", summary["total"]),
        ("Active", summary["active"]),
        ("Inactive", summary["inactive"]),
        ("With Yahoo Info", summary["with_info"]),
    ]

    for column, (label, value) in zip(
        metric_columns,
        metric_data,
    ):
        column.metric(label, f"{value:,}")

    st.divider()

    # -----------------------------------------------------
    # FILTER OPTIONS
    # -----------------------------------------------------

    try:
        filter_options = get_symbol_filter_options(
            symbol_table
        )

    except Exception as exc:
        st.error(f"Unable to load symbol filters: {exc}")
        return

    # -----------------------------------------------------
    # DIRECTORY FILTERS
    # -----------------------------------------------------

    filter_col1, filter_col2, filter_col3, filter_col4 = (
        st.columns([2.2, 1.1, 1.1, 1.1])
    )

    with filter_col1:
        search = st.text_input(
            "Search",
            placeholder="Symbol or company name...",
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

    exchange_filter = (
        None if exchange == "All" else exchange
    )

    sector_filter = (
        None if sector == "All" else sector
    )

    # -----------------------------------------------------
    # PAGINATION SETTINGS
    # -----------------------------------------------------

    page_size_col, page_info_col = st.columns([1, 3])

    with page_size_col:
        page_size = st.selectbox(
            "Rows per page",
            PAGE_SIZE_OPTIONS,
            index=1,
            key="symbols_page_size",
        )

    # Reset page when filters or asset type change.
    filter_signature = (
        selected_asset,
        search,
        status,
        exchange_filter,
        sector_filter,
        page_size,
    )

    if st.session_state.get(
        "symbols_filter_signature"
    ) != filter_signature:

        st.session_state.symbols_page = 1
        st.session_state.symbols_filter_signature = (
            filter_signature
        )

    current_page = st.session_state.get(
        "symbols_page",
        1,
    )

    # -----------------------------------------------------
    # LOAD DIRECTORY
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

    # Correct page if the filtered result set shrinks.
    if current_page > total_pages:
        st.session_state.symbols_page = total_pages
        st.rerun()

    records = result["records"]

    with page_info_col:
        st.caption(
            f'{result["total_records"]:,} matching symbols'
            f' · Page {result["page"]} of {total_pages}'
        )

    # -----------------------------------------------------
    # SPLIT VIEW
    # -----------------------------------------------------

    directory_col, detail_col = st.columns(
        [1.25, 1],
        gap="large",
    )

    with directory_col:

        st.subheader("Symbol Directory")

        render_symbol_directory(records)

        # -------------------------------------------------
        # SYMBOL SELECTION
        # -------------------------------------------------

        if records:

            symbol_lookup = {
                row["symbol_id"]: (
                    f'{row.get("symbol") or "Unknown"}'
                    f' — {row.get("name") or "No name"}'
                )
                for row in records
            }

            selection_key = (
                f"symbols_selected_{symbol_table}"
            )

            current_selection = st.session_state.get(
                selection_key
            )

            valid_ids = list(symbol_lookup.keys())

            if current_selection not in valid_ids:
                current_selection = valid_ids[0]

            selected_symbol_id = st.selectbox(
                "Select symbol to inspect",
                options=valid_ids,
                index=valid_ids.index(current_selection),
                format_func=lambda value: symbol_lookup[value],
                key=f"symbols_selector_{symbol_table}",
            )

            st.session_state[selection_key] = (
                selected_symbol_id
            )

        else:
            selected_symbol_id = None

        # -------------------------------------------------
        # PAGINATION
        # -------------------------------------------------

        st.divider()

        previous_col, page_col, next_col = st.columns(
            [1, 2, 1]
        )

        with previous_col:
            if st.button(
                "← Previous",
                disabled=current_page <= 1,
                width="stretch",
                key="symbols_previous",
            ):
                st.session_state.symbols_page = (
                    current_page - 1
                )
                st.rerun()

        with page_col:
            st.markdown(
                f"<div style='text-align:center; padding-top:8px;'>"
                f"Page <b>{current_page}</b> / {total_pages}"
                f"</div>",
                unsafe_allow_html=True,
            )

        with next_col:
            if st.button(
                "Next →",
                disabled=current_page >= total_pages,
                width="stretch",
                key="symbols_next",
            ):
                st.session_state.symbols_page = (
                    current_page + 1
                )
                st.rerun()

    # -----------------------------------------------------
    # DETAIL PANEL
    # -----------------------------------------------------

    with detail_col:

        st.subheader("Symbol Information")

        if selected_symbol_id is not None:

            try:
                details = get_symbol_details(
                    symbol_table=symbol_table,
                    symbol_id=selected_symbol_id,
                )
            except Exception as exc:
                st.error(f"Unable to load symbol details: {exc}")
                return

            detail_view = st.segmented_control(
                "Symbol view",
                options=["Overview", "Price & indicators"],
                default="Overview",
                key=f"symbols_detail_view_{symbol_table}",
            )

            if detail_view == "Price & indicators":
                try:
                    render_symbol_price_chart(
                        symbol_id=selected_symbol_id,
                        asset_key=selected_asset,
                        symbol=str(details.get("symbol") or "Selected symbol"),
                        symbol_table=symbol_table,
                    )
                except Exception as exc:
                    st.error(f"Unable to load price chart data: {exc}")
            else:
                render_symbol_details(details)

        else:
            st.info(
                "No symbol selected. Adjust your filters "
                "or search for a symbol."
            )



