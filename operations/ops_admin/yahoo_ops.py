import streamlit as st
from streamlit_option_menu import option_menu
from datetime import datetime

from config.logger import log, clear_log
from config.db_config import ASSET_CHOICE_MAP

from core.ui_helpers import action_button, show_message
from core.widgets import get_horizontal_internal_tab_styles

from services.equity.yahoo.yahoo_service import insert_yahoo_price_data
from services.equity.indicator.indicator_engine import refresh_indicators


# --------------------------------------------------------------------------
st.session_state.setdefault("yahoo_message", None)

# Each card has its own accent colour, set through the container key.
# The accent drives the top edge, the icon badge and the action button.
PAGE_STYLE = """
<style>
/* ---------- card accents (container key -> colour) ---------- */
.st-key-card_price      { --accent: #2563EB; }   /* blue   */
.st-key-card_indicators { --accent: #0D9488; }   /* teal   */
.st-key-card_rs         { --accent: #7C3AED; }   /* violet */

/* ---------- card ---------- */
[class*="st-key-card_"] {
    padding: 1.1rem 1.35rem 1.2rem;
    background: linear-gradient(180deg, #FFFFFF 0%, #F8FAFC 100%);
    border: 1px solid #E5E7EB;
    border-top: 4px solid var(--accent, #2563EB);
    border-radius: 16px;
    box-shadow: 0 6px 20px rgba(15, 23, 42, .07);
}

/* ---------- card header ---------- */
.card-head { display: flex; align-items: center; gap: 14px; margin-bottom: 14px; }
.card-head .badge {
    flex: 0 0 44px;
    width: 44px; height: 44px;
    display: flex; align-items: center; justify-content: center;
    border-radius: 12px;
    font-size: 1.25rem;
    background: linear-gradient(
        135deg,
        var(--accent, #2563EB),
        color-mix(in srgb, var(--accent, #2563EB) 55%, #FFFFFF)
    );
    box-shadow: 0 6px 14px color-mix(in srgb, var(--accent, #2563EB) 35%, transparent);
}
.card-head .title { font-size: 1.2rem; font-weight: 800; color: #0F172A; line-height: 1.25; }
.card-head .desc  { font-size: .95rem; color: #64748B; margin-top: 2px; }

/* ---------- inputs ---------- */
[class*="st-key-card_"] label[data-testid="stWidgetLabel"] p {
    font-size: .92rem !important; font-weight: 600; color: #334155;
}
[class*="st-key-card_"] div[data-baseweb="select"] > div,
[class*="st-key-card_"] div[data-baseweb="input"] > div {
    min-height: 42px;
    border-radius: 10px !important;
    border-color: #E5E7EB !important;
    background: #FFFFFF !important;
    font-size: 1rem;
}
[class*="st-key-card_"] div[data-baseweb="select"] > div:hover,
[class*="st-key-card_"] div[data-baseweb="input"] > div:hover {
    border-color: var(--accent, #2563EB) !important;
}
[class*="st-key-card_"] div[data-baseweb="select"] > div:focus-within,
[class*="st-key-card_"] div[data-baseweb="input"] > div:focus-within {
    border-color: var(--accent, #2563EB) !important;
    box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent, #2563EB) 22%, transparent);
}
[class*="st-key-card_"] hr {
    margin: .9rem 0 !important;
    border-color: #E5E7EB !important;
}

/* ---------- action buttons: accent gradient ---------- */
[class*="st-key-card_"] .stButton > button {
    width: 100%;
    min-height: 3rem;
    border: none;
    border-radius: 10px;
    background: linear-gradient(
        135deg,
        var(--accent, #2563EB),
        color-mix(in srgb, var(--accent, #2563EB) 70%, #000000)
    );
    box-shadow: 0 6px 14px color-mix(in srgb, var(--accent, #2563EB) 35%, transparent);
    transition: filter .15s ease, transform .15s ease;
}
[class*="st-key-card_"] .stButton > button,
[class*="st-key-card_"] .stButton > button p {
    color: #FFFFFF;
    font-size: 1rem;
    font-weight: 600;
}
[class*="st-key-card_"] .stButton > button:hover {
    filter: brightness(1.08);
    transform: translateY(-1px);
}

/* ---------- progress + alerts ---------- */
[data-testid="stProgress"] [role="progressbar"] { border-radius: 999px; }
[data-testid="stProgress"] [role="progressbar"] > div {
    background: linear-gradient(90deg, #2563EB, #7C3AED) !important;
    border-radius: 999px;
}
[data-testid="stProgress"] p { font-size: .95rem; color: #475569; }
[data-testid="stAlert"] { border-radius: 12px; font-size: 1rem; }
</style>
"""


# --------------------------------------------------------------------------
def get_asset_choice(key: str) -> tuple[str, str]:

    asset_label = st.selectbox(
        "Asset type",
        list(ASSET_CHOICE_MAP.keys()),
        key=key
    )

    return asset_label, ASSET_CHOICE_MAP[asset_label]


# --------------------------------------------------------------------------
def section_header(title: str, description: str, icon: str = "📊") -> None:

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


# --------------------------------------------------------------------------
def operation_price_data(progress_placeholder):

    with st.container(key="card_price"):

        section_header(
            "Price data",
            "Download historical prices from Yahoo Finance for the selected asset type.",
            icon="☁️"
        )

        asset_col, symbols_col, date_col = st.columns([1.2, 2, 1.2])

        with asset_col:
            asset_label, asset_type = get_asset_choice("yahoo_price_asset")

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

        # Numerical progress only — no graphical progress bar
        progress_text = {}

        def update_progress(timeframe, completed, total):

            if timeframe not in progress_text:
                progress_text[timeframe] = st.empty()

            progress_text[timeframe].caption(
                f"**{timeframe}** — {completed:,} / {total:,} symbols processed"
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


# --------------------------------------------------------------------------
# def operation_indicators(progress_placeholder):

#     indicator_col, rs_col = st.columns(2, gap="large")

#     # ==============================================================
#     # TECHNICAL INDICATORS
#     # ==============================================================

#     with indicator_col:

#         with st.container(key="card_indicators"):

#             section_header(
#                 "Technical Indicators",
#                 "Recalculate technical indicators for the selected asset type.",
#                 icon="📈"
#             )

#             asset_label, asset_type = get_asset_choice(
#                 "yahoo_indicator_asset"
#             )

#             st.divider()

#             progress_bars = {}

#             def update_indicator_progress(
#                 timeframe,
#                 completed,
#                 total
#             ):

#                 if timeframe not in progress_bars:
#                     progress_bars[timeframe] = st.empty()

#                 progress = (
#                     min(completed / total, 1.0)
#                     if total > 0 else 0.0
#                 )

#                 progress_bars[timeframe].progress(
#                     progress,
#                     text=(
#                         f"{timeframe} | "
#                         f"{completed:,} / {total:,} symbols processed"
#                     )
#                 )

#             def indicator_task():

#                 try:

#                     log(f"Refreshing indicators for {asset_type}")

#                     refresh_indicators(
#                         asset_types=[asset_type],
#                         progress_callback=update_indicator_progress,
#                     )

#                     st.session_state.yahoo_message = (
#                         f"{asset_label} Indicators update successful."
#                     )

#                 except Exception as e:

#                     st.session_state.yahoo_message = f"ERROR: {e}"
#                     raise

#             action_button(
#                 "Refresh Indicators",
#                 indicator_task,
#                 transparent_overlay=True
#             )

#     # ==============================================================
#     # RELATIVE STRENGTH
#     # ==============================================================

#     with rs_col:

#         with st.container(key="card_rs"):

#             section_header(
#                 "Relative Strength",
#                 "Calculate Relative Strength for India Equity.",
#                 icon="⚡"
#             )

#             rs_asset_type = ASSET_CHOICE_MAP["INDIA Equity"]

#             st.text_input(
#                 "Asset type",
#                 value="INDIA Equity",
#                 disabled=True,
#                 key="yahoo_rs_asset"
#             )

#             st.divider()

#             rs_progress_bars = {}

#             def update_rs_progress(
#                 timeframe,
#                 phase,
#                 completed,
#                 total
#             ):

#                 if timeframe not in rs_progress_bars:
#                     rs_progress_bars[timeframe] = st.empty()

#                 progress = (
#                     min(completed / total, 1.0)
#                     if total > 0 else 0.0
#                 )

#                 rs_progress_bars[timeframe].progress(
#                     progress,
#                     text=(
#                         f"{timeframe} | {phase} | "
#                         f"{completed:,} / {total:,} symbols processed"
#                     )
#                 )

#             def rs_task():

#                 try:

#                     from services.equity.indicator.rs_engine import (
#                         run_rs_engine
#                     )

#                     log(f"Starting RS computation for {rs_asset_type}")

#                     run_rs_engine(
#                         asset_type=rs_asset_type,
#                         progress_callback=update_rs_progress,
#                     )

#                     st.session_state.yahoo_message = (
#                         "India Equity Relative Strength update successful."
#                     )

#                 except Exception as e:

#                     st.session_state.yahoo_message = f"ERROR: {e}"
#                     raise

#             action_button(
#                 "Update Relative Strength",
#                 rs_task,
#                 transparent_overlay=True
#             )

def operation_indicators(progress_placeholder):

    indicator_col, rs_col = st.columns(2, gap="large")

    # ==============================================================
    # TECHNICAL INDICATORS
    # ==============================================================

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

            # Numerical progress only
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

                    log(f"Refreshing indicators for {asset_type}")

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

    # ==============================================================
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

            # Numerical progress only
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

                    from services.equity.indicator.rs_engine import (
                        run_rs_engine
                    )

                    log(f"Starting RS computation for {rs_asset_type}")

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



# --------------------------------------------------------------------------
def handle_yahoo_operations():

    st.markdown(PAGE_STYLE, unsafe_allow_html=True)

    operations = ["Price data", "Indicators"]

    choice = option_menu(
        menu_title=None,
        options=operations,
        icons=["cloud-download", "bar-chart-line"],
        menu_icon="",
        default_index=0,
        orientation="horizontal",
        styles=get_horizontal_internal_tab_styles()
    )

    message_placeholder = st.empty()
    progress_placeholder = st.empty()

    form_container = st.container()

    operations_map = {
        "Price data": lambda: operation_price_data(progress_placeholder),
        "Indicators": lambda: operation_indicators(progress_placeholder),
    }

    if choice in operations_map:
        with form_container:
            operations_map[choice]()

    with message_placeholder.container():
        show_message("yahoo_message")


# --------------------------------------------------------------------------