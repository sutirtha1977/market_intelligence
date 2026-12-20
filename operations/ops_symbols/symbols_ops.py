# operations/ops_symbols/symbols_ops.py

from html import escape
import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from config.db_config import ASSET_CHOICE_MAP
from core.styles import COLOR_MAP, DEFAULT_ACCENT, FONT_FAMILY, THEME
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
# COLOR TONES
# Every tone comes from core.styles. Color encodes a category
# (which part of the profile, what kind of number), never decoration.
# =========================================================

TONES = {
    "primary": DEFAULT_ACCENT.main,
    "teal": COLOR_MAP["teal-50"],
    "violet": COLOR_MAP["violet-70"],
    "green": THEME["up"],
    "red": THEME["down"],
    "orange": COLOR_MAP["orange-70"],
    "yellow": COLOR_MAP["yellow-70"],
    "gray": COLOR_MAP["gray-50"],
}


# =========================================================
# PAGE STYLE
# Uses the app's --mi-* theme variables when present and falls
# back to core.styles values, so light and dark both work.
# =========================================================

PAGE_STYLE = """
<style>
html, body, [class*="st-"], .stMarkdown, button, input {
    font-family: __FONT__;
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
   PANELS
--------------------------------------------------------- */

.st-key-sy_filters,
.st-key-sy_directory,
.st-key-sy_detail {
    background: __SURFACE__;
    border: 1px solid __BORDER__ !important;
    border-radius: 12px;
    box-shadow: __SHADOW__;
}

.st-key-sy_filters [data-testid="stWidgetLabel"] p {
    font-size: 0.78rem;
    font-weight: 500;
    color: __TEXT_2__;
}

.sy-card-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.6rem;
}

.sy-card-title {
    font-size: 1rem;
    font-weight: 650;
    color: __TEXT__;
}

.sy-card-sub {
    margin: 0.1rem 0 0.7rem 0;
    font-size: 0.83rem;
    color: __TEXT_2__;
}

.sy-count {
    padding: 0.12rem 0.65rem;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    color: __ACCENT__;
    background: color-mix(in srgb, __ACCENT__ 14%, transparent);
}

.sy-pager {
    text-align: center;
    font-size: 0.85rem;
    color: __TEXT_2__;
}


/* ---------------------------------------------------------
   UNIVERSE KPIs  (color = status, bar = share of the universe)
--------------------------------------------------------- */

.sy-kpis {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    gap: 0.8rem;
    margin: 0.4rem 0 1rem 0;
}

.sy-kpi {
    --tone: #2563EB;
    padding: 0.8rem 1rem 0.75rem 1rem;
    border: 1px solid __BORDER__;
    border-radius: 12px;
    background: __SURFACE__;
    box-shadow: __SHADOW__;
}

.sy-kpi-label {
    display: flex;
    align-items: center;
    gap: 0.45rem;
    font-size: 0.8rem;
    font-weight: 500;
    color: __TEXT_2__;
}

.sy-dot {
    flex: none;
    width: 0.55rem;
    height: 0.55rem;
    border-radius: 50%;
    background: var(--tone);
}

.sy-kpi-value {
    margin-top: 0.1rem;
    font-size: 1.7rem;
    font-weight: 700;
    line-height: 1.2;
    letter-spacing: -0.02em;
    font-variant-numeric: tabular-nums;
    color: __TEXT__;
}

.sy-kpi-sub {
    font-size: 0.78rem;
    color: __TEXT_2__;
}

.sy-bar {
    height: 4px;
    margin-top: 0.55rem;
    border-radius: 999px;
    overflow: hidden;
    background: color-mix(in srgb, var(--tone) 16%, transparent);
}

.sy-bar span {
    display: block;
    height: 100%;
    border-radius: 999px;
    background: var(--tone);
}


/* ---------------------------------------------------------
   SYMBOL HEADER + FACT CHIPS
--------------------------------------------------------- */

.sy-symbol {
    font-size: 1.6rem;
    font-weight: 700;
    line-height: 1.15;
    letter-spacing: -0.02em;
    color: __TEXT__;
}

.sy-name {
    margin-top: 0.1rem;
    font-size: 0.9rem;
    color: __TEXT_2__;
}

.sy-facts {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
    gap: 0.6rem;
    margin: 0.8rem 0 0.5rem 0;
}

.sy-fact {
    --tone: #2563EB;
    padding: 0.45rem 0.75rem;
    border-left: 3px solid var(--tone);
    border-radius: 0 8px 8px 0;
    background: color-mix(in srgb, var(--tone) 9%, transparent);
}

.sy-fact-label {
    font-size: 0.74rem;
    font-weight: 500;
    color: __TEXT_2__;
}

.sy-fact-value {
    font-size: 1.05rem;
    font-weight: 650;
    font-variant-numeric: tabular-nums;
    color: __TEXT__;
}


/* ---------------------------------------------------------
   PROFILE SECTIONS
--------------------------------------------------------- */

.sy-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
    gap: 0.8rem;
    margin-top: 0.6rem;
}

.sy-section {
    --tone: #2563EB;
    padding: 0.65rem 0.9rem 0.3rem 0.9rem;
    border: 1px solid __BORDER__;
    border-radius: 10px;
    background: color-mix(in srgb, var(--tone) 4%, transparent);
}

.sy-section-title {
    display: flex;
    align-items: center;
    gap: 0.45rem;
    margin-bottom: 0.2rem;
    font-size: 0.86rem;
    font-weight: 650;
    color: __TEXT__;
}

.sy-row {
    display: flex;
    justify-content: space-between;
    gap: 1rem;
    padding: 0.4rem 0;
    border-top: 1px dashed __BORDER__;
    font-size: 0.84rem;
}

.sy-row-label { color: __TEXT_2__; }

.sy-row-value {
    font-weight: 600;
    text-align: right;
    font-variant-numeric: tabular-nums;
    color: __TEXT__;
}

.sy-up   { color: __UP__; }
.sy-down { color: __DOWN__; }


/* ---------------------------------------------------------
   EMPTY STATE
--------------------------------------------------------- */

.sy-empty {
    padding: 3rem 1rem;
    text-align: center;
    border: 1px dashed __BORDER__;
    border-radius: 12px;
    background: __SURFACE__;
}

.sy-empty-title { margin-bottom: 0.2rem; font-size: 1rem; font-weight: 600; color: __TEXT__; }
.sy-empty-text  { font-size: 0.87rem; color: __TEXT_2__; }


/* ---------------------------------------------------------
   TABLE
--------------------------------------------------------- */

div[data-testid="stDataFrame"] {
    border: 1px solid __BORDER__;
    border-radius: 10px;
    overflow: hidden;
}

@media (max-width: 720px) {
    .sy-symbol { font-size: 1.35rem; }
}
</style>
"""

_CSS_TOKENS = {
    "__FONT__": FONT_FAMILY,
    "__TEXT__": f"var(--mi-text, {THEME['text']})",
    "__TEXT_2__": f"var(--mi-text-secondary, {THEME['text_secondary']})",
    "__BORDER__": f"var(--mi-border, {THEME['border']})",
    "__SURFACE__": f"var(--mi-surface, {THEME['surface']})",
    "__SHADOW__": THEME["card_shadow"],
    "__ACCENT__": DEFAULT_ACCENT.main,
    "__UP__": THEME["up"],
    "__DOWN__": THEME["down"],
}


def _inject_css() -> None:
    """Inject page CSS. st.html takes no layout space (st.markdown leaves a gap)."""

    css = PAGE_STYLE

    for token, value in _CSS_TOKENS.items():
        css = css.replace(token, value)

    if hasattr(st, "html"):
        st.html(css)
    else:
        st.markdown(css, unsafe_allow_html=True)


# =========================================================
# DISPLAY CONFIGURATION
# =========================================================

PAGE_SIZE_OPTIONS = [25, 50, 100, 200]

# (label, field, optional fallback fields...) - the first field present is shown.
DETAIL_SECTIONS = {
    "Classification": [
        ("Sector", "sectorDisp", "sector"),
        ("Industry", "industryDisp", "industry"),
    ],
    "Market statistics": [
        ("Market capitalization", "marketCap"),
        ("Beta", "beta"),
        ("52-week high", "fiftyTwoWeekHigh"),
        ("52-week low", "fiftyTwoWeekLow"),
        ("All-time high", "allTimeHigh"),
        ("All-time low", "allTimeLow"),
    ],
    "Valuation": [
        ("Trailing P/E", "trailingPE"),
        ("PEG ratio", "pegRatio"),
        ("Book value", "bookValue"),
        ("Price / book", "priceToBook"),
        ("Trailing EPS", "trailingEps"),
    ],
    "Financial health": [
        ("Current ratio", "currentRatio"),
        ("Quick ratio", "quickRatio"),
        ("Debt / equity", "debtToEquity"),
    ],
    "Profitability": [
        ("Return on equity", "returnOnEquity"),
        ("Gross margin", "grossMargins"),
        ("EBITDA margin", "ebitdaMargins"),
        ("Operating margin", "operatingMargins"),
    ],
    "Growth and cash flow": [
        ("Revenue growth", "revenueGrowth"),
        ("Revenue per share", "revenuePerShare"),
        ("Free cash flow", "freeCashflow"),
        ("Operating cash flow", "operatingCashflow"),
    ],
    "Share statistics": [
        ("Float shares", "floatShares"),
        ("Shares outstanding", "sharesOutstanding"),
        ("Implied shares outstanding", "impliedSharesOutstanding"),
    ],
}

SECTION_TONES = {
    "Classification": TONES["primary"],
    "Market statistics": TONES["teal"],
    "Valuation": TONES["violet"],
    "Financial health": TONES["green"],
    "Profitability": TONES["orange"],
    "Growth and cash flow": TONES["yellow"],
    "Share statistics": TONES["gray"],
}

IDENTITY_FIELDS = [
    ("Exchange", "exchange"),
    ("Series", "series"),
    ("Symbol ID", "symbol_id"),
]

TEXT_FIELDS = {
    "sector", "sectorDisp", "industry", "industryDisp",
    "exchange", "series", "symbol_id",
}

LARGE_NUMBER_FIELDS = {
    "marketCap", "freeCashflow", "operatingCashflow",
    "floatShares", "sharesOutstanding", "impliedSharesOutstanding",
}

PERCENT_FIELDS = {
    "grossMargins", "ebitdaMargins", "operatingMargins",
    "revenueGrowth", "returnOnEquity",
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

    if field in TEXT_FIELDS:
        return str(value)

    if field in LARGE_NUMBER_FIELDS:
        return format_large_number(value)

    if field in PERCENT_FIELDS:
        return format_percentage(value)

    return format_number(value)


def _value_class(field, value) -> str:
    """Green / red for signed percentage metrics (margins, growth, ROE)."""

    if field not in PERCENT_FIELDS:
        return ""

    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""

    if number > 0:
        return " sy-up"

    if number < 0:
        return " sy-down"

    return ""


def _first_present(details, fields):
    for field in fields:
        if field in details and not is_missing(details.get(field)):
            return field

    return None


def _pct(part, whole) -> float:
    try:
        return 100.0 * float(part) / float(whole) if whole else 0.0
    except (TypeError, ValueError):
        return 0.0


# =========================================================
# HTML BUILDERS
# =========================================================

def _empty_state(title: str, text: str) -> None:
    st.markdown(
        '<div class="sy-empty">'
        f'<div class="sy-empty-title">{escape(title)}</div>'
        f'<div class="sy-empty-text">{escape(text)}</div>'
        '</div>',
        unsafe_allow_html=True,
    )


def _kpi_html(label, value, sub, tone, pct=None) -> str:
    bar = (
        f'<div class="sy-bar"><span style="width:{pct:.1f}%"></span></div>'
        if pct is not None
        else ""
    )

    return (
        f'<div class="sy-kpi" style="--tone:{tone}">'
        f'<div class="sy-kpi-label"><span class="sy-dot"></span>{escape(label)}</div>'
        f'<div class="sy-kpi-value">{int(value):,}</div>'
        f'<div class="sy-kpi-sub">{escape(sub)}</div>'
        f'{bar}'
        '</div>'
    )


def _facts_html(items) -> str:
    if not items:
        return ""

    cells = "".join(
        f'<div class="sy-fact" style="--tone:{tone}">'
        f'<div class="sy-fact-label">{escape(label)}</div>'
        f'<div class="sy-fact-value">{escape(value)}</div>'
        '</div>'
        for label, value, tone in items
    )

    return f'<div class="sy-facts">{cells}</div>'


def _section_html(title, fields, details, tone) -> str:
    rows = []

    for item in fields:
        label, candidates = item[0], item[1:]
        field = _first_present(details, candidates)

        if field is None:
            continue

        value = details[field]

        rows.append(
            '<div class="sy-row">'
            f'<span class="sy-row-label">{escape(label)}</span>'
            f'<span class="sy-row-value{_value_class(field, value)}">'
            f'{escape(display_detail_value(field, value))}'
            '</span>'
            '</div>'
        )

    if not rows:
        return ""

    return (
        f'<div class="sy-section" style="--tone:{tone}">'
        f'<div class="sy-section-title"><span class="sy-dot"></span>{escape(title)}</div>'
        f'{"".join(rows)}'
        '</div>'
    )


# =========================================================
# SYMBOL DIRECTORY TABLE
# =========================================================

def render_symbol_directory(records, key: str):
    if not records:
        _empty_state(
            "No symbols match these filters",
            "Clear a filter or try a shorter search.",
        )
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
        height=520,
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

def _quick_facts(details) -> str:
    """The four numbers an analyst checks first."""

    items = []

    if not is_missing(details.get("marketCap")):
        items.append(
            ("Market cap", format_large_number(details["marketCap"]), TONES["primary"])
        )

    if not is_missing(details.get("trailingPE")):
        items.append(
            ("Trailing P/E", format_number(details["trailingPE"]), TONES["violet"])
        )

    if not is_missing(details.get("beta")):
        items.append(
            ("Beta", format_number(details["beta"]), TONES["orange"])
        )

    low = details.get("fiftyTwoWeekLow")
    high = details.get("fiftyTwoWeekHigh")

    if not is_missing(low) and not is_missing(high):
        items.append(
            (
                "52-week range",
                f"{format_number(low)} – {format_number(high)}",
                TONES["teal"],
            )
        )

    return _facts_html(items)


def render_symbol_heading(details):
    symbol = details.get("symbol") or "Unknown"
    name = details.get("name") or "Company information unavailable"

    st.markdown(
        f'<div class="sy-symbol">{escape(str(symbol))}</div>'
        f'<div class="sy-name">{escape(str(name))}</div>',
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
                "Cash / spot",
                icon=":material/show_chart:",
                color="blue",
            )


def render_symbol_details(details):
    sections = [
        _section_html(
            "Identity",
            IDENTITY_FIELDS,
            details,
            TONES["gray"],
        )
    ]

    for title, fields in DETAIL_SECTIONS.items():
        sections.append(
            _section_html(
                title,
                fields,
                details,
                SECTION_TONES[title],
            )
        )

    grid = "".join(section for section in sections if section)

    st.markdown(
        f'<div class="sy-grid">{grid}</div>',
        unsafe_allow_html=True,
    )

    summary = details.get("longBusinessSummary")

    if not is_missing(summary):
        st.space("small")

        with st.expander("Business summary", expanded=False):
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
            "Yahoo Finance information hasn't been loaded "
            "for this symbol yet."
        )


# =========================================================
# PRICE CHART DATA
# =========================================================

OHLC = ["open", "high", "low", "close"]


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


def _with_alpha(color: str, alpha: float) -> str:
    """Hex color to rgba(); neutral grey when the color isn't a 6-digit hex."""

    value = str(color).lstrip("#")

    if len(value) == 6:
        try:
            red, green, blue = (
                int(value[index:index + 2], 16)
                for index in (0, 2, 4)
            )
            return f"rgba({red},{green},{blue},{alpha})"
        except ValueError:
            pass

    return f"rgba(128,128,128,{alpha})"


def _chart_facts(data: pd.DataFrame) -> str:
    """Last close, move vs prior bar, and the window's high / low."""

    frame = data.copy()

    for column in OHLC:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")

    frame = frame.dropna(subset=OHLC).sort_values("date")

    if frame.empty:
        return ""

    last = frame.iloc[-1]
    direction = TONES["gray"]
    items = []
    change_text = None

    if len(frame) > 1:
        previous = float(frame.iloc[-2]["close"])

        if previous:
            change = float(last["close"]) / previous - 1
            direction = TONES["green"] if change >= 0 else TONES["red"]
            change_text = f"{change * 100:+,.2f}%"

    items.append(("Last close", format_number(last["close"]), direction))

    if change_text:
        items.append(("Change vs prior bar", change_text, direction))

    items.append(("Window high", format_number(frame["high"].max()), TONES["teal"]))
    items.append(("Window low", format_number(frame["low"].min()), TONES["orange"]))

    try:
        items.append(
            (
                "Latest bar",
                pd.to_datetime(last["date"]).strftime("%d-%b-%Y"),
                TONES["primary"],
            )
        )
    except (TypeError, ValueError):
        pass

    return _facts_html(items)


# =========================================================
# PRICE CHART BUILDER
# =========================================================

def _build_price_chart(
    data: pd.DataFrame,
    palette: dict[str, str],
) -> go.Figure:

    chart_data = data.copy().sort_values("date")

    for column in OHLC:
        chart_data[column] = pd.to_numeric(
            chart_data[column],
            errors="coerce",
        )

    chart_data = chart_data.dropna(subset=OHLC)

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        row_heights=[0.72, 0.28],
        vertical_spacing=0.05,
    )

    def series(column):
        if column not in chart_data:
            return None

        values = pd.to_numeric(chart_data[column], errors="coerce")

        return values if values.notna().any() else None

    # -----------------------------------------------------
    # PRICE PANEL - BOLLINGER BAND (drawn first, sits under candles)
    # -----------------------------------------------------

    lower = series("bb_lower")
    upper = series("bb_upper")
    middle = series("bb_middle")

    band_line = _with_alpha(palette["accent"], 0.55)

    if lower is not None and upper is not None:

        fig.add_trace(
            go.Scatter(
                x=chart_data["date"],
                y=lower,
                mode="lines",
                name="Lower band",
                legendgroup="bb",
                showlegend=False,
                line={"color": band_line, "width": 1},
            ),
            row=1,
            col=1,
        )

        fig.add_trace(
            go.Scatter(
                x=chart_data["date"],
                y=upper,
                mode="lines",
                name="Bollinger bands",
                legendgroup="bb",
                line={"color": band_line, "width": 1},
                fill="tonexty",
                fillcolor=_with_alpha(palette["accent"], 0.08),
            ),
            row=1,
            col=1,
        )

    if middle is not None:
        fig.add_trace(
            go.Scatter(
                x=chart_data["date"],
                y=middle,
                mode="lines",
                name="Middle band",
                showlegend=False,
                line={
                    "color": palette["text_2"],
                    "width": 1,
                    "dash": "dot",
                },
            ),
            row=1,
            col=1,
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
    # RSI PANEL
    # Colors avoid green / red here: those mean up / down on the price panel.
    # -----------------------------------------------------

    rsi_lines = (
        ("rsi_9", "RSI 9", palette["accent"], 1.6),
        ("ema_rsi_9_3", "EMA RSI 9,3", TONES["violet"], 1.4),
        ("wma_rsi_9_21", "WMA RSI 9,21", TONES["orange"], 1.4),
    )

    rsi_data_available = False

    for column, label, color, width in rsi_lines:

        values = series(column)

        if values is None:
            continue

        rsi_data_available = True

        fig.add_trace(
            go.Scatter(
                x=chart_data["date"],
                y=values,
                mode="lines",
                name=label,
                line={"color": color, "width": width},
                connectgaps=False,
            ),
            row=2,
            col=1,
        )

    # -----------------------------------------------------
    # RSI NEUTRAL ZONE + REFERENCE LEVELS
    # -----------------------------------------------------

    if rsi_data_available:

        fig.add_hrect(
            y0=30,
            y1=70,
            fillcolor=_with_alpha(palette["accent"], 0.06),
            line_width=0,
            row=2,
            col=1,
        )

        fig.add_hline(
            y=70,
            line_color=_with_alpha(palette["down"], 0.6),
            line_dash="dot",
            line_width=1,
            row=2,
            col=1,
        )

        fig.add_hline(
            y=30,
            line_color=_with_alpha(palette["up"], 0.6),
            line_dash="dot",
            line_width=1,
            row=2,
            col=1,
        )

    # -----------------------------------------------------
    # LAYOUT
    # -----------------------------------------------------

    fig.update_layout(
        height=560,
        margin={"l": 8, "r": 8, "t": 28, "b": 8},
        paper_bgcolor=palette["surface"],
        plot_bgcolor=palette["surface"],
        font={
            "color": palette["text"],
            "family": FONT_FAMILY,
            "size": 11,
        },
        hovermode="x unified",
        legend={"orientation": "h", "y": 1.05, "x": 0},
        xaxis_rangeslider_visible=False,
    )

    fig.update_xaxes(showgrid=False)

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

    interval_col, history_col = st.columns(
        [1, 1.3],
        vertical_alignment="bottom",
    )

    with interval_col:
        timeframe = st.segmented_control(
            "Interval",
            options=["1d", "1wk", "1mo"],
            default="1d",
            key=f"symbols_chart_interval_{symbol_table}",
        ) or "1d"

    with history_col:
        bars = st.segmented_control(
            "History",
            options=[90, 180, 365],
            default=180,
            format_func=lambda value: f"{value} bars",
            key=f"symbols_chart_history_{symbol_table}",
        ) or 180

    with st.spinner("Loading stored price and indicator data..."):

        data = _load_price_chart_data(
            symbol_id=int(symbol_id),
            asset_key=asset_key,
            bars=bars,
            timeframe=timeframe,
        )

    if data.empty:
        st.info(
            "No stored price history for this symbol and interval. "
            "Try a different interval."
        )
        return

    required_columns = {"date", *OHLC}
    missing_columns = required_columns.difference(data.columns)

    if missing_columns:
        st.error(
            "Price data is missing required fields: "
            + ", ".join(sorted(missing_columns))
        )
        return

    valid = data.copy()

    for column in OHLC:
        valid[column] = pd.to_numeric(valid[column], errors="coerce")

    if valid.dropna(subset=OHLC).empty:
        st.info(
            "No valid price bars for this symbol and interval. "
            "Try a different interval."
        )
        return

    st.markdown(_chart_facts(data), unsafe_allow_html=True)

    palette = (
        DARK
        if getattr(st.context.theme, "type", "light") == "dark"
        else LIGHT
    )

    st.plotly_chart(
        _build_price_chart(valid, palette),
        width="stretch",
    )

    st.caption(
        f"{symbol}: stored OHLC prices with Bollinger Bands and RSI 9, "
        "EMA RSI 9,3 and WMA RSI 9,21. The shaded RSI zone is 30–70. "
        "Analytical data only; not investment advice."
    )


# =========================================================
# STATE CALLBACKS
# =========================================================

def _clear_filters(symbol_table: str) -> None:
    st.session_state["symbols_search"] = ""
    st.session_state["symbols_status"] = None
    st.session_state[f"symbols_exchange_{symbol_table}"] = "All"
    st.session_state[f"symbols_sector_{symbol_table}"] = "All"


def _clear_selection() -> None:
    st.session_state["symbols_selected"] = None


# =========================================================
# MAIN PAGE
# =========================================================

def handle_symbols_operations():

    _inject_css()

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
    # UNIVERSE KPIs
    # -----------------------------------------------------

    try:
        summary = get_symbol_summary(symbol_table)

    except Exception as exc:
        st.error(f"Couldn't load the symbol summary: {exc}")
        return

    total = summary["total"]

    kpis = "".join(
        (
            _kpi_html(
                "Total symbols",
                total,
                f"in {asset_labels[selected_asset]}",
                TONES["primary"],
                100,
            ),
            _kpi_html(
                "Active",
                summary["active"],
                f"{_pct(summary['active'], total):.0f}% of the universe",
                TONES["green"],
                _pct(summary["active"], total),
            ),
            _kpi_html(
                "Inactive",
                summary["inactive"],
                f"{_pct(summary['inactive'], total):.0f}% of the universe",
                TONES["red"],
                _pct(summary["inactive"], total),
            ),
            _kpi_html(
                "With company profile",
                summary["with_info"],
                f"{_pct(summary['with_info'], total):.0f}% profile coverage",
                TONES["violet"],
                _pct(summary["with_info"], total),
            ),
        )
    )

    st.markdown(
        f'<div class="sy-kpis">{kpis}</div>',
        unsafe_allow_html=True,
    )

    # -----------------------------------------------------
    # FILTERS
    # -----------------------------------------------------

    try:
        filter_options = get_symbol_filter_options(symbol_table)

    except Exception as exc:
        st.error(f"Couldn't load the symbol filters: {exc}")
        return

    with st.container(border=True, key="sy_filters"):

        (
            search_col,
            status_col,
            exchange_col,
            sector_col,
            size_col,
            clear_col,
        ) = st.columns(
            [2.4, 1.6, 1.2, 1.4, 0.9, 0.9],
            vertical_alignment="bottom",
        )

        with search_col:
            search = st.text_input(
                "Search symbols",
                placeholder="Ticker or company name",
                key="symbols_search",
            )

        with status_col:
            status = st.segmented_control(
                "Status",
                options=["Active", "Inactive"],
                key="symbols_status",
                help="Leave empty to show both.",
            ) or "All"

        with exchange_col:
            exchange = st.selectbox(
                "Exchange",
                ["All", *filter_options["exchanges"]],
                key=f"symbols_exchange_{symbol_table}",
            )

        with sector_col:
            sector = st.selectbox(
                "Sector",
                ["All", *filter_options["sectors"]],
                key=f"symbols_sector_{symbol_table}",
            )

        with size_col:
            page_size = st.selectbox(
                "Rows per page",
                PAGE_SIZE_OPTIONS,
                index=1,
                key="symbols_page_size",
            )

        with clear_col:
            filters_active = bool(search) or status != "All" or (
                exchange != "All" or sector != "All"
            )

            st.button(
                "Clear",
                icon=":material/filter_alt_off:",
                disabled=not filters_active,
                on_click=_clear_filters,
                args=(symbol_table,),
                width="stretch",
                key="symbols_clear_filters",
            )

    exchange_filter = None if exchange == "All" else exchange
    sector_filter = None if sector == "All" else sector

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

    st.session_state.setdefault("symbols_directory_generation", 0)

    if st.session_state.get("symbols_filter_signature") != filter_signature:

        st.session_state.symbols_page = 1
        st.session_state.symbols_filter_signature = filter_signature
        st.session_state.symbols_directory_generation += 1

    current_page = st.session_state.get("symbols_page", 1)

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
        st.error(f"Couldn't load symbols: {exc}")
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
    # MASTER / DETAIL LAYOUT
    # Directory on the left, the selected symbol stays visible on the right.
    # -----------------------------------------------------

    directory_col, detail_col = st.columns([5, 6], gap="medium")

    with directory_col:

        with st.container(border=True, key="sy_directory"):

            st.markdown(
                '<div class="sy-card-head">'
                '<span class="sy-card-title">Directory</span>'
                f'<span class="sy-count">{result["total_records"]:,} matches</span>'
                '</div>'
                '<div class="sy-card-sub">'
                'Select a row to open its profile and price chart.'
                '</div>',
                unsafe_allow_html=True,
            )

            selection = render_symbol_directory(
                records,
                key=directory_key,
            )

            previous_col, page_col, next_col = st.columns(
                [1, 1.2, 1],
                vertical_alignment="center",
            )

            with previous_col:
                if st.button(
                    "Previous",
                    icon=":material/arrow_back:",
                    disabled=current_page <= 1,
                    width="stretch",
                    key="symbols_previous",
                ):
                    st.session_state.symbols_page = current_page - 1
                    st.rerun()

            with page_col:
                st.markdown(
                    f'<div class="sy-pager">Page <b>{current_page}</b> '
                    f'of {total_pages}</div>',
                    unsafe_allow_html=True,
                )

            with next_col:
                if st.button(
                    "Next",
                    icon=":material/arrow_forward:",
                    disabled=current_page >= total_pages,
                    width="stretch",
                    key="symbols_next",
                ):
                    st.session_state.symbols_page = current_page + 1
                    st.rerun()

    # -----------------------------------------------------
    # SELECTION (kept while paging, cleared on universe change)
    # -----------------------------------------------------

    selected_rows = (
        selection.selection.rows
        if selection is not None
        else []
    )

    if selected_rows:
        selected_row = selected_rows[0]

        if 0 <= selected_row < len(records):
            st.session_state["symbols_selected"] = (
                symbol_table,
                records[selected_row]["symbol_id"],
            )

    stored = st.session_state.get("symbols_selected")

    selected_symbol_id = (
        stored[1]
        if stored and stored[0] == symbol_table
        else None
    )

    # -----------------------------------------------------
    # SELECTED SYMBOL
    # -----------------------------------------------------

    with detail_col:

        if selected_symbol_id is None:
            _empty_state(
                "No symbol selected",
                "Pick a row in the directory to see its profile, "
                "valuation and price chart.",
            )
            return

        try:
            details = get_symbol_details(
                symbol_table=symbol_table,
                symbol_id=selected_symbol_id,
            )

        except Exception as exc:
            st.error(f"Couldn't load symbol details: {exc}")
            return

        if not details:
            st.info("No details are available for this symbol.")
            return

        with st.container(border=True, key="sy_detail"):

            heading_col, close_col = st.columns(
                [5, 1.3],
                vertical_alignment="top",
            )

            with heading_col:
                render_symbol_heading(details)

            with close_col:
                st.button(
                    "Close",
                    icon=":material/close:",
                    type="tertiary",
                    on_click=_clear_selection,
                    width="stretch",
                    key="symbols_clear_selection",
                )

            facts = _quick_facts(details)

            if facts:
                st.markdown(facts, unsafe_allow_html=True)

            detail_view = st.segmented_control(
                "View",
                options=["Overview", "Price & indicators"],
                default="Overview",
                key=f"symbols_detail_view_{symbol_table}",
                label_visibility="collapsed",
            ) or "Overview"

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
                    st.error(f"Couldn't load price chart data: {exc}")

            else:
                render_symbol_details(details)