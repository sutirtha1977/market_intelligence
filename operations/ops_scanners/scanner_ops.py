# operations/ops_scanners/scanner_ops.py

import html
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

import numpy as np
import pandas as pd
import streamlit as st
from streamlit_option_menu import option_menu

from config.db_config import ASSET_CHOICE_MAP
from core.styles import COLOR_MAP, DEFAULT_ACCENT, FONT_FAMILY, THEME
from core.ui_helpers import action_button
from core.widgets import get_horizontal_internal_tab_styles

from services.scanners.weekly_buy.weekly_buy_entry_engine import weekly_buy_entry_engine
from services.scanners.momentum_buy.momentum_buy_entry_engine import momentum_buy_entry_engine
from services.scanners.future_sell.future_sell_entry_engine import future_sell_entry_engine
from services.scanners.chandelier_buy.chandelier_buy_entry_engine import chandelier_buy_entry_engine


RUN_LABEL = "Run scan"


# --------------------------------------------------------------------------
# STYLE
# All colors, fonts and shadows come from core.styles (THEME / COLOR_MAP).
# --------------------------------------------------------------------------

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
   SCANNER HEADER
--------------------------------------------------------- */

.sc-head {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.25rem 0.7rem;
    margin: 0.2rem 0 0.8rem 0;
}

.sc-title {
    font-size: 1.25rem;
    font-weight: 650;
    letter-spacing: -0.01em;
    color: __TEXT__;
}

.sc-chip {
    padding: 0.12rem 0.6rem;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 600;
    color: var(--sc-ink);
    background: var(--sc-soft);
}

.sc-desc {
    flex-basis: 100%;
    max-width: 70ch;
    font-size: 0.88rem;
    line-height: 1.45;
    color: __TEXT_2__;
}


/* ---------------------------------------------------------
   OPTIONS TOOLBAR
--------------------------------------------------------- */

.st-key-scanner_bar {
    background: __SURFACE__;
    border: 1px solid __BORDER__ !important;
    border-radius: 10px;
    box-shadow: __SHADOW__;
}

.st-key-scanner_bar [data-testid="stWidgetLabel"] p {
    font-size: 0.78rem;
    font-weight: 500;
    color: __TEXT_2__;
}


/* ---------------------------------------------------------
   RUN BUTTON  (the only filled control on the page)
--------------------------------------------------------- */

.st-key-scanner_run,
.st-key-scanner_run [data-testid="stElementContainer"],
.st-key-scanner_run [data-testid="stButton"] {
    width: 100% !important;
}

.st-key-scanner_run button {
    width: 100% !important;
    height: 2.5rem;
    justify-content: center;
    white-space: nowrap;
    font-weight: 600;
    border: none !important;
    border-radius: 8px;
    background: var(--sc-accent) !important;
    transition: background-color 0.12s ease;
}

.st-key-scanner_run button,
.st-key-scanner_run button p {
    color: #fff !important;
}

.st-key-scanner_run button:hover { background: var(--sc-ink) !important; }

.st-key-scanner_run button:focus-visible {
    outline: 2px solid var(--sc-ink);
    outline-offset: 2px;
}


/* ---------------------------------------------------------
   SCAN RULES
--------------------------------------------------------- */

div[data-testid="stExpander"] {
    background: __SURFACE__;
    border-color: __BORDER__;
    border-radius: 10px;
}

.sc-rules-note {
    margin-bottom: 0.4rem;
    font-size: 0.85rem;
    color: __TEXT_2__;
}

.sc-rules {
    list-style: none;
    margin: 0;
    padding: 0;
    columns: 2;
    column-gap: 2.5rem;
}

.sc-rules li {
    position: relative;
    break-inside: avoid;
    padding: 0.45rem 0 0.45rem 1.5rem;
    border-bottom: 1px solid __BORDER__;
    font-size: 0.84rem;
    line-height: 1.4;
    color: __TEXT__;
}

/* check mark: every condition must hold */
.sc-rules li::before {
    content: "";
    position: absolute;
    left: 0.1rem;
    top: 0.62rem;
    width: 0.55rem;
    height: 0.3rem;
    border-left: 2px solid var(--sc-accent);
    border-bottom: 2px solid var(--sc-accent);
    transform: rotate(-45deg);
}

@media (max-width: 900px) {
    .sc-rules { columns: 1; }
}


/* ---------------------------------------------------------
   RESULTS SUMMARY STRIP
--------------------------------------------------------- */

.sc-strip {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 1px;
    margin: 0.5rem 0 0.9rem 0;
    border: 1px solid __BORDER__;
    border-radius: 10px;
    overflow: hidden;
    background: __BORDER__;
    box-shadow: __SHADOW__;
}

.sc-cell {
    padding: 0.7rem 1rem;
    background: __SURFACE__;
}

.sc-label {
    font-size: 0.78rem;
    font-weight: 500;
    color: __TEXT_2__;
}

.sc-val {
    font-size: 1.15rem;
    font-weight: 650;
    letter-spacing: -0.01em;
    font-variant-numeric: tabular-nums;
    color: __TEXT__;
}

/* the signal count is the one thing this page is for */
.sc-cell:first-child .sc-val {
    font-size: 1.7rem;
    line-height: 1.25;
    color: var(--sc-ink);
}

.sc-meta {
    padding-bottom: 0.45rem;
    text-align: right;
    font-size: 0.8rem;
    color: __TEXT_2__;
}


/* ---------------------------------------------------------
   EMPTY STATE
--------------------------------------------------------- */

.sc-empty {
    margin-top: 0.5rem;
    padding: 2.6rem 1rem;
    text-align: center;
    border: 1px dashed __BORDER__;
    border-radius: 10px;
    background: __SURFACE__;
}

.sc-empty-title { margin-bottom: 0.2rem; font-size: 1rem; font-weight: 600; color: __TEXT__; }
.sc-empty-text  { font-size: 0.87rem; color: __TEXT_2__; }


/* ---------------------------------------------------------
   TABLE
--------------------------------------------------------- */

div[data-testid="stDataFrame"] {
    border: 1px solid __BORDER__;
    border-radius: 10px;
    overflow: hidden;
}

@media (prefers-reduced-motion: reduce) {
    .st-key-scanner_run button { transition: none; }
}
</style>
"""

_CSS_TOKENS = {
    "__FONT__": FONT_FAMILY,
    "__TEXT__": THEME["text"],
    "__TEXT_2__": THEME["text_secondary"],
    "__BORDER__": THEME["border"],
    "__SURFACE__": THEME["surface"],
    "__SHADOW__": THEME["card_shadow"],
}


@dataclass(frozen=True)
class Tone:
    """Per-scanner color: solid accent, soft tint, and dark ink for text."""

    accent: str
    soft: str
    ink: str


# Color carries meaning here: blue = core setup, green = long,
# violet = momentum / model-driven, red = short.
TONE_WEEKLY = Tone(DEFAULT_ACCENT.main, DEFAULT_ACCENT.soft, DEFAULT_ACCENT.dark)
TONE_LONG = Tone(COLOR_MAP["bullish"], COLOR_MAP["bullish-bg"], COLOR_MAP["green-90"])
TONE_MOMENTUM = Tone(COLOR_MAP["ai-accent"], COLOR_MAP["ai-accent-bg"], COLOR_MAP["violet-90"])
TONE_SHORT = Tone(COLOR_MAP["bearish"], COLOR_MAP["bearish-bg"], COLOR_MAP["red-90"])


def inject_css(tone: Tone) -> None:
    """
    Inject page CSS and the selected scanner's color variables.

    Uses st.html when available so the style block takes no space
    on the page (st.markdown leaves an empty gap).
    """

    css = PAGE_STYLE

    for token, value in _CSS_TOKENS.items():
        css = css.replace(token, value)

    css += (
        "<style>:root { "
        f"--sc-accent: {tone.accent}; "
        f"--sc-soft: {tone.soft}; "
        f"--sc-ink: {tone.ink}; "
        "}</style>"
    )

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
    side: str  # "Long" or "Short"
    description: str
    params: tuple[Param, ...]
    run: Callable[..., Any]
    tone: Tone
    conditions: tuple[str, ...] = ()

    @property
    def results_key(self) -> str:
        return f"scanner_{self.key}_results"

    @property
    def ran_at_key(self) -> str:
        return f"scanner_{self.key}_ran_at"


SCANNERS = (

    Scanner(
        key="weekly",
        title="Weekly",
        icon="calendar-week",
        side="Long",
        description="Rising weekly trend with relative strength and improving momentum.",
        params=scanner_params(weekly_only=True),
        run=weekly_buy_entry_engine,
        tone=TONE_WEEKLY,
        conditions=(
            "Relative Strength (RS) ≥ 0",
            "OBV ≥ OBV SMA(21)",
            "Weekly Close > SMA(20)",
            "Weekly Low ≤ Lowest Low of Previous 4 Weeks",
            "SMA(20) is rising – Current SMA(20) > SMA(20) from 2 weeks ago",
            "Weekly Close ≥ Previous Week Close",
            "RSI(3) > RSI(9)",
            "RSI(9) > EMA(RSI(9), 3)",
            "EMA(RSI(9), 3) > WMA(RSI(9), 21)",
            "Weekly RSI(3) > 50",
            "Weekly Price Change < 10%",
            "For India equities: Weekly Close ≥ 100",
        ),
    ),

    Scanner(
        key="chandelier_buy",
        title="Chandelier buy",
        icon="graph-up-arrow",
        side="Long",
        description=(
            "Weekly Bollinger Band breakout confirmed by a Chandelier Exit "
            "buy signal and bullish momentum."
        ),
        params=scanner_params(),
        run=chandelier_buy_entry_engine,
        tone=TONE_LONG,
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

    Scanner(
        key="momentum",
        title="Momentum",
        icon="speedometer2",
        side="Long",
        description="Weekly close crossing above the 20-week average as RSI momentum turns up.",
        params=scanner_params(),
        run=momentum_buy_entry_engine,
        tone=TONE_MOMENTUM,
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

    Scanner(
        key="future_sell",
        title="Future sell",
        icon="graph-down-arrow",
        side="Short",
        description="Weekly RSI turning down through its 21-period average, with negative relative strength.",
        params=scanner_params(),
        run=future_sell_entry_engine,
        tone=TONE_SHORT,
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

DATE_COLUMNS = ("signal_date", "Signal Date", "Date")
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


def _demo_candles(seed: int) -> pd.DataFrame:
    offsets = np.arange(-60, 61)
    rng = np.random.default_rng(seed)
    close = (
        100
        + 0.07 * (offsets + 60)
        + 2.5 * np.sin(offsets / 10)
        + rng.normal(0, 0.35, size=len(offsets))
    )
    open_price = np.empty_like(close)
    open_price[0] = close[0] + rng.normal(0, 0.4)
    open_price[1:] = close[:-1] + rng.normal(0, 0.4, size=len(offsets) - 1)
    wick = rng.uniform(0.2, 0.8, size=len(offsets))

    return pd.DataFrame({
        "offset": offsets.astype(str),
        "open": open_price.round(2),
        "close": close.round(2),
        "low": (np.minimum(open_price, close) - wick).round(2),
        "high": (np.maximum(open_price, close) + wick).round(2),
    })


def _demo_price_indicator_spec(seed: int, timeframe: str) -> dict[str, Any]:
    offsets = np.arange(-60, 61)
    data = _demo_candles(seed)
    signal_candle = data.loc[data["offset"] == "0"].iloc[0]
    data["RSI"] = (
        50
        + 17 * np.sin(offsets / (7 + seed % 5) + seed / 10)
        + 5 * np.cos(offsets / 3 + seed / 13)
    ).clip(0, 100).round(1)
    data["RS"] = (
        0.22 * np.sin(offsets / (8 + seed % 4) + seed / 8)
        + 0.08 * np.cos(offsets / 3.5)
    ).round(3)
    obv_rng = np.random.default_rng(seed + 100)
    data["OBV"] = (
        50_000 + np.cumsum(obv_rng.normal(0, 220, size=len(offsets)))
    ).round(0)
    rsi_color = (
        COLOR_MAP["blue-60"]
        if timeframe == "Weekly"
        else COLOR_MAP["violet-70"]
    )

    return {
        "dataset": {"source": data},
        "animation": False,
        "tooltip": {
            "trigger": "axis",
            "confine": True,
            "axisPointer": {
                "type": "cross",
                "lineStyle": {
                    "color": COLOR_MAP["text-muted"],
                    "type": "dashed",
                },
            },
        },
        "axisPointer": {"link": [{"xAxisIndex": "all"}]},
        "grid": [
            {
                "left": 48,
                "right": 12,
                "top": "2%",
                "height": "52%",
                "containLabel": True,
            },
            {
                "left": 48,
                "right": 12,
                "top": "58%",
                "height": "11%",
                "containLabel": True,
            },
            {
                "left": 48,
                "right": 12,
                "top": "72%",
                "height": "11%",
                "containLabel": True,
            },
            {
                "left": 48,
                "right": 12,
                "top": "86%",
                "height": "11%",
                "containLabel": True,
            },
        ],
        "xAxis": [
            {
                "type": "category",
                "gridIndex": 0,
                "axisLabel": {"show": False},
                "axisLine": {"show": False},
            },
            {
                "type": "category",
                "gridIndex": 1,
                "axisLabel": {"show": False},
                "axisLine": {"show": False},
            },
            {
                "type": "category",
                "gridIndex": 2,
                "axisLabel": {"show": False},
                "axisLine": {"show": False},
            },
            {
                "type": "category",
                "gridIndex": 3,
                "name": "Candles from signal",
                "nameLocation": "middle",
                "nameGap": 26,
                "axisLabel": {
                    "interval": 29,
                    "color": COLOR_MAP["text-muted"],
                    "fontSize": 10,
                },
                "axisLine": {
                    "lineStyle": {"color": COLOR_MAP["border-light"]},
                },
            },
        ],
        "yAxis": [
            {
                "type": "value",
                "gridIndex": 0,
                "name": "Price",
                "scale": True,
                "axisLabel": {
                    "color": COLOR_MAP["text-muted"],
                    "fontSize": 10,
                },
                "axisLine": {"show": False},
                "splitLine": {
                    "show": True,
                    "lineStyle": {
                        "color": COLOR_MAP["border-light"],
                        "type": "dashed",
                    },
                },
            },
            {
                "type": "value",
                "gridIndex": 1,
                "name": "RSI",
                "min": 0,
                "max": 100,
                "splitNumber": 2,
                "axisLabel": {
                    "color": COLOR_MAP["text-muted"],
                    "fontSize": 10,
                },
                "axisLine": {"show": False},
                "splitLine": {
                    "show": True,
                    "lineStyle": {
                        "color": COLOR_MAP["border-light"],
                        "type": "dashed",
                    },
                },
            },
            {
                "type": "value",
                "gridIndex": 2,
                "name": "RS",
                "scale": True,
                "axisLabel": {
                    "color": COLOR_MAP["text-muted"],
                    "fontSize": 10,
                },
                "axisLine": {"show": False},
                "splitLine": {
                    "show": True,
                    "lineStyle": {
                        "color": COLOR_MAP["border-light"],
                        "type": "dashed",
                    },
                },
            },
            {
                "type": "value",
                "gridIndex": 3,
                "name": "OBV",
                "scale": True,
                "axisLabel": {
                    "color": COLOR_MAP["text-muted"],
                    "fontSize": 10,
                },
                "axisLine": {"show": False},
                "splitLine": {
                    "show": True,
                    "lineStyle": {
                        "color": COLOR_MAP["border-light"],
                        "type": "dashed",
                    },
                },
            },
        ],
        "series": [
            {
                "type": "candlestick",
                "xAxisIndex": 0,
                "yAxisIndex": 0,
                "encode": {
                    "x": "offset",
                    "y": ["open", "close", "low", "high"],
                },
                "itemStyle": {
                    "color": COLOR_MAP["bullish"],
                    "color0": COLOR_MAP["bearish"],
                    "borderColor": COLOR_MAP["bullish"],
                    "borderColor0": COLOR_MAP["bearish"],
                },
                "markLine": {
                    "silent": True,
                    "symbol": "none",
                    "label": {
                        "formatter": "{b}",
                        "position": "insideEndTop",
                        "fontSize": 10,
                    },
                    "lineStyle": {
                        "type": "dashed",
                        "color": COLOR_MAP["text-muted"],
                    },
                    "data": [
                        {
                            "name": "Signal",
                            "xAxis": "0",
                            "label": {"show": False},
                        },
                        {
                            "name": "Signal High",
                            "yAxis": float(signal_candle["high"]),
                            "lineStyle": {
                                "color": COLOR_MAP["bullish"],
                                "width": 1.5,
                            },
                        },
                        {
                            "name": "Signal Low",
                            "yAxis": float(signal_candle["low"]),
                            "lineStyle": {
                                "color": COLOR_MAP["bearish"],
                                "width": 1.5,
                            },
                        },
                    ],
                },
            },
            {
                "type": "line",
                "name": "RSI",
                "xAxisIndex": 1,
                "yAxisIndex": 1,
                "encode": {"x": "offset", "y": "RSI"},
                "showSymbol": False,
                "smooth": True,
                "lineStyle": {"color": rsi_color, "width": 1.8},
                "markLine": {
                    "silent": True,
                    "symbol": "none",
                    "label": {"show": False},
                    "lineStyle": {
                        "type": "dashed",
                        "color": COLOR_MAP["text-muted"],
                    },
                    "data": [
                        {"yAxis": 30, "label": {"show": False}},
                        {"yAxis": 70, "label": {"show": False}},
                        {"xAxis": "0", "label": {"show": False}},
                    ],
                },
            },
            {
                "type": "line",
                "name": "RS",
                "xAxisIndex": 2,
                "yAxisIndex": 2,
                "encode": {"x": "offset", "y": "RS"},
                "showSymbol": False,
                "smooth": True,
                "lineStyle": {
                    "color": COLOR_MAP["teal-50"],
                    "width": 1.8,
                },
                "markLine": {
                    "silent": True,
                    "symbol": "none",
                    "label": {"show": False},
                    "lineStyle": {
                        "type": "dashed",
                        "color": COLOR_MAP["text-muted"],
                    },
                    "data": [
                        {"yAxis": 0, "label": {"show": False}},
                        {"xAxis": "0", "label": {"show": False}},
                    ],
                },
            },
            {
                "type": "line",
                "name": "OBV",
                "xAxisIndex": 3,
                "yAxisIndex": 3,
                "encode": {"x": "offset", "y": "OBV"},
                "showSymbol": False,
                "smooth": True,
                "lineStyle": {
                    "color": COLOR_MAP["orange-70"],
                    "width": 1.8,
                },
                "markLine": {
                    "silent": True,
                    "symbol": "none",
                    "label": {"show": False},
                    "lineStyle": {
                        "type": "dashed",
                        "color": COLOR_MAP["text-muted"],
                    },
                    "data": [{"xAxis": "0", "label": {"show": False}}],
                },
            },
        ],
    }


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


def _summary_strip(cells: list[tuple[str, str]]) -> str:
    body = "".join(
        '<div class="sc-cell">'
        f'<div class="sc-label">{html.escape(label)}</div>'
        f'<div class="sc-val">{html.escape(value)}</div>'
        '</div>'
        for label, value in cells
    )

    return f'<div class="sc-strip">{body}</div>'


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
    Render the year-filtered signals and chart workspace.
    """

    data = st.session_state.get(scanner.results_key)

    if data is None:

        _empty_state(
            "Run a scan to see signals",
            f"Set the options above, then select {RUN_LABEL}.",
        )

        return

    df = _signals_frame(data)

    if not isinstance(df, pd.DataFrame) or df.empty:

        _empty_state(
            "No signals found",
            "Nothing matched these settings. Try an earlier start year "
            "or a longer lookback.",
        )

        return

    try:

        table, date_col = _prepare_signals(df)
        has_dates = bool(date_col) and table[date_col].notna().any()

        current_year = datetime.now().year
        selected_year = "all"

        head_year, head_meta, head_export = st.columns(
            [1.2, 3.8, 1.2],
            gap="medium",
            vertical_alignment="bottom",
        )

        # ---- Last run ----
        ran_at = st.session_state.get(scanner.ran_at_key)

        if ran_at:
            head_meta.markdown(
                f'<div class="sc-meta">Last run {html.escape(ran_at)}</div>',
                unsafe_allow_html=True,
            )

        # ---- Year filter ----
        if has_dates:

            available_years = sorted(
                table[date_col].dropna().dt.year.unique(),
                reverse=True,
            )

            year_options = [
                str(current_year),
                *(
                    str(year)
                    for year in available_years
                    if year != current_year
                ),
            ]

            with head_year:
                selected_year = st.selectbox(
                    "Signal year",
                    options=year_options,
                    key=f"{scanner.key}_signal_year",
                    help="Choose a year to view its signals.",
                )

            table = table.loc[
                table[date_col].dt.year == int(selected_year)
            ].copy()

            if table.empty:

                _empty_state(
                    f"No signals in {selected_year}",
                    "Choose another year to see its signals.",
                )

                return

        # ---- Export ----
        with head_export:
            st.download_button(
                "Download CSV",
                data=table.to_csv(index=False).encode("utf-8"),
                file_name=f"{scanner.key}_signals_{selected_year}.csv",
                mime="text/csv",
                key=f"{scanner.key}_download",
                width="stretch",
            )

        # ---- Summary strip ----
        cells = [("Signals", f"{len(table):,}")]

        symbol_col = next(
            (col for col in SYMBOL_COLUMNS if col in table.columns),
            None,
        )

        if symbol_col:
            cells.append(
                ("Unique symbols", f"{table[symbol_col].nunique():,}")
            )

        if has_dates and table[date_col].notna().any():
            cells.append(
                ("Latest signal", table[date_col].max().strftime("%d-%b-%Y"))
            )
            cells.append(
                ("Earliest signal", table[date_col].min().strftime("%d-%b-%Y"))
            )

        st.markdown(_summary_strip(cells), unsafe_allow_html=True)

        # ---- Table ----
        column_config = {
            "ID": None,
            "signal_high": st.column_config.NumberColumn(
                "Signal high",
                format="localized",
                width="small",
            ),
            "signal_low": st.column_config.NumberColumn(
                "Signal low",
                format="localized",
                width="small",
            ),
            "signal_close": st.column_config.NumberColumn(
                "Signal close",
                format="localized",
                width="small",
            ),
            "signal_open": st.column_config.NumberColumn(
                "Signal open",
                format="localized",
                width="small",
            ),
            "Symbol": st.column_config.TextColumn(
                width="small",
                pinned=True,
            ),
            "Signal Timeframe": st.column_config.TextColumn(
                "Timeframe",
                width="small",
            ),
            "Sector": st.column_config.TextColumn(
                width="medium",
            ),
            "Market Cap (Cr)": st.column_config.NumberColumn(
                "Market cap (Cr)",
                format="localized",
                width="medium",
                help="Market capitalization in crore rupees.",
            ),
        }

        if date_col:
            column_config[date_col] = st.column_config.DateColumn(
                "Signal date",
                format="DD-MMM-YYYY",
                width=120,
                pinned=True,
            )

        signals_pane, charts_pane = st.columns(
            [0.85, 3.15],
            gap="medium",
            vertical_alignment="top",
        )

        with signals_pane:
            st.markdown("#### Signals")
            selection = st.dataframe(
                table,
                width="stretch",
                height=480,
                hide_index=True,
                column_config=column_config,
                on_select="rerun",
                selection_mode="single-row",
                key=(
                    f"{scanner.key}_signals_{selected_year}_"
                    f"{ran_at or 'not-run'}"
                ),
                alt=f"{scanner.key.title()} scanner signals",
            )

        selected_rows = selection.selection.rows
        selected_signal = (
            table.iloc[selected_rows[0]]
            if selected_rows and selected_rows[0] < len(table)
            else None
        )

        selected_context = None
        if selected_signal is not None and symbol_col:
            selected_symbol = str(selected_signal[symbol_col])
            signal_date = (
                selected_signal[date_col]
                if date_col
                else None
            )
            signal_date_text = (
                signal_date.strftime("%d-%b-%Y")
                if signal_date is not None and pd.notna(signal_date)
                else "Signal date unavailable"
            )
            selected_context = (
                f"{html.escape(selected_symbol)} | "
                f"{html.escape(signal_date_text)}"
            )

        with charts_pane:
            st.markdown("#### Price charts")
            if selected_context:
                st.caption(f"Selected signal: {selected_context}")
            else:
                st.caption("Select a signal row to link the charts to it.")

            weekly_pane, daily_pane = st.columns(2, gap="small")

            for pane, timeframe, seed in (
                (weekly_pane, "Weekly", 17),
                (daily_pane, "Daily", 31),
            ):
                with pane:
                    with st.container(border=True):
                        st.markdown(f"##### {timeframe}")
                        st.echarts_chart(
                            _demo_price_indicator_spec(seed, timeframe),
                            width="stretch",
                            height=620,
                            key=(
                                f"{scanner.key}_{selected_year}_"
                                f"{timeframe.lower()}_demo"
                            ),
                            alt=(
                                f"Synthetic {timeframe.lower()} price, RSI, "
                                "RS, and OBV around a signal"
                            ),
                        )

    except Exception as e:

        st.error(
            f"Couldn't show the signals: {e}. "
            f"Run the scan again; if this keeps happening, "
            f"check the scanner's output columns."
        )


# --------------------------------------------------------------------------
# PAGE
# --------------------------------------------------------------------------

def render_header(scanner: Scanner) -> None:
    """Scanner name, direction and a one-line description."""

    st.markdown(
        '<div class="sc-head">'
        f'<span class="sc-title">{html.escape(scanner.title)}</span>'
        f'<span class="sc-chip">{html.escape(scanner.side)} signals</span>'
        f'<div class="sc-desc">{html.escape(scanner.description)}</div>'
        '</div>',
        unsafe_allow_html=True,
    )


def render_scanner(scanner: Scanner) -> None:
    """
    Header, options toolbar (parameters + run button),
    collapsible rules, then the signals and chart workspace.
    """

    render_header(scanner)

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

            with st.container(key="scanner_run"):
                action_button(RUN_LABEL, task)

    # ------------------------------------------------------
    # RULES
    # ------------------------------------------------------

    if scanner.conditions:

        count = len(scanner.conditions)

        with st.expander(f"Scan rules ({count})"):

            items = "".join(
                f"<li>{html.escape(condition)}</li>"
                for condition in scanner.conditions
            )

            st.markdown(
                f'<div class="sc-rules-note">'
                f'A signal matches when all {count} conditions are true.'
                f'</div>'
                f'<ul class="sc-rules">{items}</ul>',
                unsafe_allow_html=True,
            )

    # ------------------------------------------------------
    # RESULTS
    # ------------------------------------------------------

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

    inject_css(selected_scanner.tone)

    render_scanner(selected_scanner)


# --------------------------------------------------------------------------