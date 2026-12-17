
import streamlit as st
from streamlit_option_menu import option_menu
from datetime import datetime

from config.logger import log, clear_log
from config.db_config import ASSET_CHOICE_MAP

from core.ui_helpers import action_button, show_message
from core.widgets import get_horizontal_internal_tab_styles

from core.styles import (
    FONT_FAMILY,
    FONT_SIZE,
    CARD_SHADOW,
    CARD_SHADOW_HOVER,
    COLOR_MAP,
    THEME,
    get_section_accent,
)

from services.equity.yahoo.yahoo_service import insert_yahoo_price_data
from services.indicator.indicator_engine import refresh_indicators


# ==========================================================
# SESSION STATE
# ==========================================================

st.session_state.setdefault("yahoo_message", None)


# ==========================================================
# DESIGN SYSTEM
# ==========================================================

PAGE_ACCENT = get_section_accent("india_equity")

PRICE_ACCENT = {
    "main": COLOR_MAP["blue-60"],
    "dark": COLOR_MAP["blue-80"],
    "soft": COLOR_MAP["blue-100"],
    "end": COLOR_MAP["blue-50"],
}

INDICATOR_ACCENT = {
    "main": COLOR_MAP["teal-50"],
    "dark": COLOR_MAP["teal-90"],
    "soft": "#CCFBF1",
    "end": COLOR_MAP["teal-70"],
}

RS_ACCENT = {
    "main": COLOR_MAP["violet-70"],
    "dark": COLOR_MAP["violet-90"],
    "soft": COLOR_MAP["violet-30"],
    "end": COLOR_MAP["violet-50"],
}


# ==========================================================
# PAGE CSS
# ==========================================================

PAGE_STYLE = f"""
<style>

/* ======================================================
   GLOBAL
   ====================================================== */

.stApp {{
    font-family: {FONT_FAMILY};
    font-size: {FONT_SIZE};
}}

/* ======================================================
   PAGE BACKGROUND
   ====================================================== */

.stApp {{
    background: {THEME["background"]};
}}

/* ======================================================
   PRICE DATA CARD
   ====================================================== */

.st-key-card_price {{
    --card-accent: {PRICE_ACCENT["main"]};
    --card-dark: {PRICE_ACCENT["dark"]};
    --card-soft: {PRICE_ACCENT["soft"]};
    --card-end: {PRICE_ACCENT["end"]};
}}

/* ======================================================
   TECHNICAL INDICATORS CARD
   ====================================================== */

.st-key-card_indicators {{
    --card-accent: {INDICATOR_ACCENT["main"]};
    --card-dark: {INDICATOR_ACCENT["dark"]};
    --card-soft: {INDICATOR_ACCENT["soft"]};
    --card-end: {INDICATOR_ACCENT["end"]};
}}

/* ======================================================
   RELATIVE STRENGTH CARD
   ====================================================== */

.st-key-card_rs {{
    --card-accent: {RS_ACCENT["main"]};
    --card-dark: {RS_ACCENT["dark"]};
    --card-soft: {RS_ACCENT["soft"]};
    --card-end: {RS_ACCENT["end"]};
}}

/* ======================================================
   CARD CONTAINER
   ====================================================== */

[class*="st-key-card_"] {{
    padding: 1.25rem 1.35rem 1.3rem;
    background: {THEME["surface"]};
    border: 1px solid {THEME["border"]};
    border-top: 5px solid var(--card-accent);
    border-radius: 16px;
    box-shadow: {CARD_SHADOW};
    transition: box-shadow .2s ease, transform .2s ease;
}}

[class*="st-key-card_"]:hover {{
    box-shadow: {CARD_SHADOW_HOVER};
    transform: translateY(-2px);
}}

/* ======================================================
   CARD HEADER
   ====================================================== */

.card-head {{
    display: flex;
    align-items: center;
    gap: 14px;
    margin-bottom: 18px;
}}

.card-head .badge {{
    flex: 0 0 46px;
    width: 46px;
    height: 46px;
    display: flex;
    align-items: center;
    justify-content: center;
    border-radius: 13px;
    font-size: 1.35rem;
    color: #FFFFFF;
    background: linear-gradient(
        135deg,
        var(--card-dark),
        var(--card-accent)
    );
    box-shadow: 0 5px 12px color-mix(
        in srgb,
        var(--card-accent) 28%,
        transparent
    );
}}

.card-head .title {{
    font-size: 1.2rem;
    font-weight: 800;
    color: {THEME["text"]};
    line-height: 1.3;
}}

.card-head .desc {{
    font-size: .9rem;
    color: {THEME["text_secondary"]};
    margin-top: 3px;
}}

/* ======================================================
   CARD INPUT LABELS
   ====================================================== */

[class*="st-key-card_"] label[data-testid="stWidgetLabel"] p {{
    font-size: .92rem !important;
    font-weight: 650;
    color: {THEME["text"]};
}}

/* ======================================================
   INPUT FIELDS
   ====================================================== */

[class*="st-key-card_"] div[data-baseweb="select"] > div,
[class*="st-key-card_"] div[data-baseweb="input"] > div {{
    min-height: 43px;
    border-radius: 10px !important;
    border: 1px solid {THEME["border"]} !important;
    background: {COLOR_MAP["white"]} !important;
    font-size: 1rem;
}}

[class*="st-key-card_"] div[data-baseweb="select"] > div:hover,
[class*="st-key-card_"] div[data-baseweb="input"] > div:hover {{
    border-color: var(--card-accent) !important;
}}

[class*="st-key-card_"] div[data-baseweb="select"] > div:focus-within,
[class*="st-key-card_"] div[data-baseweb="input"] > div:focus-within {{
    border-color: var(--card-accent) !important;
    box-shadow: 0 0 0 3px color-mix(
        in srgb,
        var(--card-accent) 18%,
        transparent
    ) !important;
}}

/* ======================================================
   DISABLED INPUT
   ====================================================== */

[class*="st-key-card_"] input:disabled {{
    background: {COLOR_MAP["gray-10"]} !important;
    color: {THEME["text_secondary"]} !important;
}}

/* ======================================================
   DIVIDERS
   ====================================================== */

[class*="st-key-card_"] hr {{
    margin: 1rem 0 !important;
    border-color: {THEME["border"]} !important;
}}

/* ======================================================
   ACTION BUTTONS
   ====================================================== */

[class*="st-key-card_"] .stButton > button {{
    width: 100%;
    min-height: 3.1rem;
    border: none !important;
    border-radius: 10px;
    color: #FFFFFF !important;
    background: linear-gradient(
        135deg,
        var(--card-accent),
        var(--card-dark)
    ) !important;
    box-shadow: 0 5px 14px color-mix(
        in srgb,
        var(--card-accent) 25%,
        transparent
    );
    transition: filter .15s ease, transform .15s ease;
}}

[class*="st-key-card_"] .stButton > button p {{
    color: #FFFFFF !important;
    font-size: 1rem;
    font-weight: 650;
}}

[class*="st-key-card_"] .stButton > button:hover {{
    filter: brightness(1.1);
    transform: translateY(-1px);
}}

/* ======================================================
   PROGRESS
   ====================================================== */

[data-testid="stProgress"] [role="progressbar"] {{
    border-radius: 999px;
}}

[data-testid="stProgress"] [role="progressbar"] > div {{
    background: {COLOR_MAP["primary-gradient"]} !important;
    border-radius: 999px;
}}

[data-testid="stProgress"] p {{
    font-size: .95rem;
    color: {THEME["text_secondary"]};
}}

/* ======================================================
   ALERTS
   ====================================================== */

[data-testid="stAlert"] {{
    border-radius: 12px;
    font-size: 1rem;
}}

/* ======================================================
   NUMERICAL PROGRESS CAPTIONS
   ====================================================== */

[class*="st-key-card_"] [data-testid="stCaptionContainer"] p {{
    color: {THEME["text_secondary"]};
    font-size: .88rem;
}}

</style>
"""


# ==========================================================
# ASSET SELECTION
# ==========================================================

def get_asset_choice(key: str) -> tuple[str, str]:

    asset_label = st.selectbox(
        "Asset type",
        list(ASSET_CHOICE_MAP.keys()),
        key=key
    )

    return asset_label, ASSET_CHOICE_MAP[asset_label]


# ==========================================================
# SECTION HEADER
# ==========================================================

def section_header(
    title: str,
    description: str,
    icon: str = "📊"
) -> None:

    st.markdown(
        f"""
        <div class="card-head">
            <div class="badge">{icon}</div>
            <div>
                <div class="title">{title}</div>
                <div class="desc">{description}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ==========================================================
# PRICE DATA OPERATION
# ==========================================================

def operation_price_data(progress_placeholder):

    with st.container(key="card_price"):

        section_header(
            "Price data",
            "Download historical prices from Yahoo Finance for the selected asset type.",
            icon="☁️"
        )

        asset_col, symbols_col, date_col = st.columns(
            [1.2, 2, 1.2]
        )

        with asset_col:

            asset_label, asset_type = get_asset_choice(
                "yahoo_price_asset"
            )

        with symbols_col:

            symbols = st.text_input(
                "Symbols",
                value="ALL",
                key="yahoo_symbols",
                help="Enter symbols to update: ALL or comma-separated."
            ).strip()

        with date_col:

            start_date = st.date_input(
                "Start date",
                value=datetime(1999, 1, 1),
                min_value=datetime(1980, 1, 1),
                max_value=datetime.today(),
                key="yahoo_start_date"
            )

        st.divider()

        progress_text = {}

        def update_progress(timeframe, completed, total):

            if timeframe not in progress_text:
                progress_text[timeframe] = st.empty()

            progress_text[timeframe].caption(
                f"**{timeframe}** — "
                f"{completed:,} / {total:,} symbols processed"
            )

        def task():

            clear_log()

            try:

                log(f"Yahoo update: {asset_type} {symbols}")

                failed = insert_yahoo_price_data(
                    asset_type=asset_type,
                    symbols=symbols,
                    start_date=start_date.strftime("%Y-%m-%d"),
                    progress_callback=update_progress,
                )

                if failed:

                    st.session_state.yahoo_message = (
                        f"FAILED: {', '.join(failed)}"
                    )

                else:

                    st.session_state.yahoo_message = (
                        f"{asset_label} Price Data update successful."
                    )

            except Exception as e:

                st.session_state.yahoo_message = f"ERROR: {e}"
                raise

        action_button(
            "Update Price Data",
            task,
            transparent_overlay=True
        )


# ==========================================================
# INDICATOR OPERATIONS
# ==========================================================

def operation_indicators(progress_placeholder):

    indicator_col, rs_col = st.columns(
        2,
        gap="large"
    )

    # ======================================================
    # TECHNICAL INDICATORS
    # ======================================================

    with indicator_col:

        with st.container(key="card_indicators"):

            section_header(
                "Technical Indicators",
                "Recalculate technical indicators for the selected asset type.",
                icon="📈"
            )

            asset_label, asset_type = get_asset_choice(
                "yahoo_indicator_asset"
            )

            st.divider()

            progress_text = {}

            def update_indicator_progress(
                timeframe,
                completed,
                total
            ):

                if timeframe not in progress_text:
                    progress_text[timeframe] = st.empty()

                progress_text[timeframe].caption(
                    f"**{timeframe}** — "
                    f"{completed:,} / {total:,} symbols processed"
                )

            def indicator_task():

                try:

                    log(
                        f"Refreshing indicators for {asset_type}"
                    )

                    refresh_indicators(
                        asset_types=[asset_type],
                        progress_callback=update_indicator_progress,
                    )

                    st.session_state.yahoo_message = (
                        f"{asset_label} Indicators update successful."
                    )

                except Exception as e:

                    st.session_state.yahoo_message = f"ERROR: {e}"
                    raise

            action_button(
                "Refresh Indicators",
                indicator_task,
                transparent_overlay=True
            )

    # ======================================================
    # RELATIVE STRENGTH
    # ==============================================================

    with rs_col:

        with st.container(key="card_rs"):

            section_header(
                "Relative Strength",
                "Calculate Relative Strength for India Equity.",
                icon="⚡"
            )

            rs_asset_type = ASSET_CHOICE_MAP["INDIA Equity"]

            st.text_input(
                "Asset type",
                value="INDIA Equity",
                disabled=True,
                key="yahoo_rs_asset"
            )

            st.divider()

            rs_progress_text = {}

            def update_rs_progress(
                timeframe,
                phase,
                completed,
                total
            ):

                if timeframe not in rs_progress_text:
                    rs_progress_text[timeframe] = st.empty()

                rs_progress_text[timeframe].caption(
                    f"**{timeframe}** — {phase} — "
                    f"{completed:,} / {total:,} symbols processed"
                )

            def rs_task():

                try:

                    from services.indicator.rs_engine import (
                        run_rs_engine
                    )

                    log(
                        f"Starting RS computation for {rs_asset_type}"
                    )

                    run_rs_engine(
                        asset_type=rs_asset_type,
                        progress_callback=update_rs_progress,
                    )

                    st.session_state.yahoo_message = (
                        "India Equity Relative Strength update successful."
                    )

                except Exception as e:

                    st.session_state.yahoo_message = f"ERROR: {e}"
                    raise

            action_button(
                "Update Relative Strength",
                rs_task,
                transparent_overlay=True
            )


# ==========================================================
# YAHOO OPERATIONS PAGE
# ==========================================================

def handle_yahoo_operations():

    st.markdown(
        PAGE_STYLE,
        unsafe_allow_html=True
    )

    operations = [
        "Price data",
        "Indicators"
    ]

    choice = option_menu(
        menu_title=None,
        options=operations,
        icons=[
            "cloud-download",
            "bar-chart-line"
        ],
        menu_icon="",
        default_index=0,
        orientation="horizontal",
        styles=get_horizontal_internal_tab_styles()
    )

    message_placeholder = st.empty()
    progress_placeholder = st.empty()

    form_container = st.container()

    operations_map = {
        "Price data": lambda: operation_price_data(
            progress_placeholder
        ),
        "Indicators": lambda: operation_indicators(
            progress_placeholder
        ),
    }

    if choice in operations_map:

        with form_container:
            operations_map[choice]()

    with message_placeholder.container():
        show_message("yahoo_message")
