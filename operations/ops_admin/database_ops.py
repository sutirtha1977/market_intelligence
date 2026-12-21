# operations/ops_admin/database_ops.py

import streamlit as st
from config.logger import log, clear_log
from core.styles import resolve_css_style_tokens
from core.ui_helpers import action_button, show_message
from database.create_equity_database import create_equity_database
# from database.create_fno_database import create_fno_database
from services.symbol.symbol_service import refresh_symbols, refresh_yahoo_symbol_info
from services.common.utility_service import upsert_nse_holidays
from services.nse.nse_future_service import refresh_india_equity_futures

# --------------------------------------------------------------------------
st.session_state.setdefault("db_message", None)
st.session_state.setdefault("db_dates_df", None)
# --------------------------------------------------------------------------
# Description on the left, action on the right. Every card uses the same
# split, so all buttons share one position and width.
CARD_COLUMNS = [3.2, 1.2]

# Each card has its own accent colour (set through the container key).
# The accent drives the left edge, the icon badge and the action button.
CARD_STYLE = resolve_css_style_tokens("""
<style>
/* ---------- card accents (container key -> colour) ---------- */
.st-key-card_setup    { --accent: ${blue_60}; --accent-dark: ${blue_80}; }   /* blue   */
.st-key-card_symbols  { --accent: ${teal_50}; --accent-dark: ${teal_90}; }   /* teal   */
.st-key-card_futures  { --accent: ${yellow_70}; --accent-dark: ${yellow_90}; }   /* amber  */
.st-key-card_calendar { --accent: ${violet_70}; --accent-dark: ${violet_90}; }   /* violet */
.st-key-card_symbols_info { --accent: ${cyan_70}; --accent-dark: ${blue_90}; } /* cyan */

/* ---------- card ---------- */
[class*="st-key-card_"] {
    padding: 1rem 1.25rem;
    margin-bottom: .6rem;
    font-family: ${font_family};
    background: linear-gradient(
        115deg,
        color-mix(in srgb, var(--accent) 5%, var(--mi-surface, ${gray_0})),
        var(--mi-surface, ${gray_0}) 68%
    );
    border: 1px solid color-mix(in srgb, var(--accent) 18%, var(--mi-border, ${gray_15}));
    border-left: 4px solid var(--accent, ${blue_60});
    border-radius: 14px;
    box-shadow: ${shadow_card};
    transition: box-shadow .2s ease;
}

[class*="st-key-card_"]:hover {
    border-color: color-mix(in srgb, var(--accent) 32%, var(--mi-border, ${gray_15}));
    box-shadow: ${shadow_large_card_hover};
}

/* ---------- card header ---------- */
.card-head { display: flex; align-items: center; gap: 12px; }
.card-head .badge {
    flex: 0 0 44px;
    width: 44px; height: 44px;
    display: flex; align-items: center; justify-content: center;
    border-radius: 11px;
    font-size: ${font_icon};
    color: var(--accent-dark, ${blue_80});
    background: color-mix(in srgb, var(--accent) 10%, var(--mi-surface, ${gray_0}));
    border: 1px solid color-mix(in srgb, var(--accent) 22%, var(--mi-border, ${gray_15}));
    box-shadow: ${shadow_card};
}
.card-head .title { font-size: ${font_heading}; font-weight: ${weight_bold}; color: var(--mi-text, ${gray_90}); line-height: 1.25; }
.card-head .desc  { font-size: ${font_body_small}; color: var(--mi-text-secondary, ${neutral}); margin-top: 2px; }

/* ---------- section label ---------- */
.sec-label {
    display: flex; align-items: center; gap: 10px;
    margin: 1.1rem 0 .55rem;
    font-size: ${font_small}; font-weight: ${weight_bold};
    letter-spacing: 1.2px; text-transform: uppercase;
    color: var(--mi-text-secondary, ${gray_70});
}
.sec-label::after {
    content: ""; flex: 1; height: 1px;
    background: linear-gradient(90deg, var(--mi-border, ${gray_30}), transparent);
}

/* ---------- action buttons: full width, equal height, accent gradient ---------- */
[data-testid="stColumn"]:has(.btn-col) [data-testid="stElementContainer"],
[data-testid="stColumn"]:has(.btn-col) [data-testid="stButton"],
[data-testid="stColumn"]:has(.btn-col) .stButton,
[data-testid="stColumn"]:has(.btn-col) div:has(> button) {
    width: 100% !important;
}
[data-testid="stColumn"]:has(.btn-col) button {
    width: 100% !important;
    min-width: 100% !important;
    height: 3rem;
    justify-content: center;
    white-space: nowrap;
    border: none;
    border-radius: 10px;
    background: linear-gradient(
        135deg,
        var(--accent-dark, ${blue_80}),
        color-mix(in srgb, var(--accent-dark, ${blue_80}) 86%, ${black})
    );
    box-shadow: ${shadow_card};
    transition: filter .15s ease, transform .15s ease, box-shadow .15s ease;
}
[data-testid="stColumn"]:has(.btn-col) button,
[data-testid="stColumn"]:has(.btn-col) button p {
    color: ${white};
    font-size: ${font_base};
    font-weight: ${weight_semibold};
}
[data-testid="stColumn"]:has(.btn-col) button:hover {
    filter: brightness(1.08);
    transform: translateY(-1px);
    box-shadow: ${shadow_large_card_hover};
}
[data-testid="stColumn"]:has(.btn-col) button:active { transform: translateY(0); }
[data-testid="stElementContainer"]:has(.btn-col) {
    display: none;
}

/* ---------- checkbox / alerts ---------- */
[class*="st-key-card_"] [data-testid="stCheckbox"] p {
    font-size: ${font_body_small}; font-weight: ${weight_semibold}; color: var(--mi-text-secondary, ${text_strong});
}
[data-testid="stAlert"] { border-radius: 12px; font-size: ${font_base}; }
</style>
""")


def button_column_marker() -> None:
    st.markdown('<span class="btn-col"></span>', unsafe_allow_html=True)
# --------------------------------------------------------------------------
def section_label(text: str) -> None:
    st.markdown(f'<div class="sec-label">{text}</div>', unsafe_allow_html=True)
# --------------------------------------------------------------------------
def card_header(title: str, description: str, icon: str = "🗄️") -> None:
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
def operation_create_database(options_slot):
    with options_slot:
        drop_existing = st.checkbox(
            "Drop existing tables",
            key="db_drop_existing",
            help="Deletes every existing table and all of its data before recreating the schema."
        )
        if drop_existing:
            st.warning(
                "All existing tables and their data will be permanently deleted.",
                icon=":material/warning:"
            )
    def task():
        try:
            clear_log()
            log(f"Creating Equity database, drop={drop_existing}")

            create_equity_database(drop_existing)

            st.session_state.db_message = (
                "Equity database created successfully!"
            )

        except Exception as e:
            log(f"Database creation failed: {e}", level="error")
            st.session_state.db_message = f"ERROR {e}"
            raise
    action_button(
        "Create Equity Database",
        task,
        transparent_overlay=True
    )

# --------------------------------------------------------------------------
def operation_refresh_symbols():
    def task():
        try:
            clear_log()
            log("Starting full symbol refresh")
            refresh_symbols()
            st.session_state.db_message = "Symbol refresh completed successfully"
        except Exception as e:
            log(f"Symbol refresh failed: {e}", level="error")
            st.session_state.db_message = f"ERROR {e}"
            raise

    action_button(
        "Refresh Symbols",
        task,
        transparent_overlay=True
    )
# --------------------------------------------------------------------------
def operation_refresh_futures():

    def task():

        try:
            clear_log()

            log("Starting India Equity Futures refresh")

            updated_count = refresh_india_equity_futures()

            st.session_state.db_message = (
                f"Futures refreshed successfully. "
                f"{updated_count} symbols updated."
            )

        except Exception as e:

            log(f"Futures refresh failed: {e}", level="error")

            st.session_state.db_message = f"ERROR {e}"

            raise

    action_button(
        "Refresh Futures",
        task,
        transparent_overlay=True
    )
# --------------------------------------------------------------------------
def operation_update_calendar():
    def task():
        try:
            clear_log()
            upsert_nse_holidays()
            st.session_state.db_message = "Exchange holidays updated successfully"
        except Exception as e:
            st.session_state.db_message = f"ERROR {e}"
    action_button(
        "Update Exchange Calendar",
        task,
        transparent_overlay=True
    )

# --------------------------------------------------------------------------
def operation_update_symbols_info():

    def task():

        try:
            clear_log()

            log("Starting Symbols Info refresh")

            refresh_yahoo_symbol_info()

            log("Symbols Info refresh completed successfully")

            st.session_state.db_message = (
                "Symbols Info updated successfully."
            )

        except Exception as e:

            log(f"Symbols Info refresh failed: {e}", level="error")

            st.session_state.db_message = f"ERROR: {e}"

            raise

    action_button(
        "Update Symbols Info",
        task,
        transparent_overlay=True
    )

# --------------------------------------------------------------------------
def handle_database_operations():
    st.markdown(CARD_STYLE, unsafe_allow_html=True)

    # st.subheader("Database operations")
    # st.caption("Set up the database and keep reference data current.")

    message_placeholder = st.empty()

    section_label("Setup")
    with st.container(key="card_setup"):
        text_col, action_col = st.columns(CARD_COLUMNS, vertical_alignment="center")
        with text_col:
            card_header(
                "Initialize equity database",
                "Create the required equity database tables and indexes.",
                icon="🛠️"
            )
            options_slot = st.container()
        with action_col:
            button_column_marker()
            operation_create_database(options_slot)

    section_label("Reference data")
    # ---------------------------------------------------------
    # SYMBOLS REFRESH
    # ---------------------------------------------------------
    with st.container(key="card_symbols"):
        text_col, action_col = st.columns(CARD_COLUMNS, vertical_alignment="center")
        with text_col:
            card_header(
                "Symbols",
                "Refresh the market symbols used by the application.",
                icon="🔤"
            )
        with action_col:
            button_column_marker()
            operation_refresh_symbols()

    # ---------------------------------------------------------
    # SYMBOLS INFO
    # ---------------------------------------------------------

    with st.container(key="card_symbols_info"):

        text_col, action_col = st.columns(
            CARD_COLUMNS,
            vertical_alignment="center"
        )

        with text_col:
            card_header(
                "Symbols Info",
                "Update company fundamentals, industry, sector and financial information.",
                icon="📊"
            )

        with action_col:
            button_column_marker()
            operation_update_symbols_info()

    # ---------------------------------------------------------
    # FUTURES
    # ---------------------------------------------------------
    with st.container(key="card_futures"):

        text_col, action_col = st.columns(
            CARD_COLUMNS,
            vertical_alignment="center"
        )

        with text_col:
            card_header(
                "Futures",
                "Synchronize NSE F&O eligible individual equity securities.",
                icon="📈"
            )

        with action_col:
            button_column_marker()
            operation_refresh_futures()
    with st.container(key="card_calendar"):
        text_col, action_col = st.columns(CARD_COLUMNS, vertical_alignment="center")
        with text_col:
            card_header(
                "NSE calendar",
                "Synchronize the NSE exchange holiday calendar.",
                icon="📅"
            )
        with action_col:
            button_column_marker()
            operation_update_calendar()

    with message_placeholder.container():
        show_message("db_message")
# --------------------------------------------------------------------------