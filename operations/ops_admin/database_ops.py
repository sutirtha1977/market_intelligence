# operations/ops_admin/database_ops.py

import streamlit as st
from config.logger import log, clear_log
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
CARD_STYLE = """
<style>
/* ---------- card accents (container key -> colour) ---------- */
.st-key-card_setup    { --accent: #2563EB; }   /* blue   */
.st-key-card_symbols  { --accent: #0D9488; }   /* teal   */
.st-key-card_futures  { --accent: #D97706; }   /* amber  */
.st-key-card_calendar { --accent: #7C3AED; }   /* violet */
.st-key-card_symbols_info { --accent: #0891B2; } /* cyan */

/* ---------- card ---------- */
[class*="st-key-card_"] {
    padding: 1rem 1.25rem;
    margin-bottom: .6rem;
    background: var(--mi-surface, #FFFFFF);
    border: 1px solid var(--mi-border, #E5E7EB);
    border-left: 4px solid var(--accent, #2563EB);
    border-radius: 14px;
    box-shadow: 0 4px 14px rgba(15, 23, 42, .06);
    transition: box-shadow .2s ease;
}

[class*="st-key-card_"]:hover {
    box-shadow: 0 10px 26px rgba(15, 23, 42, .11);
}

/* ---------- card header ---------- */
.card-head { display: flex; align-items: center; gap: 12px; }
.card-head .badge {
    flex: 0 0 44px;
    width: 44px; height: 44px;
    display: flex; align-items: center; justify-content: center;
    border-radius: 11px;
    font-size: 1.25rem;
    background: linear-gradient(
        135deg,
        var(--accent, #2563EB),
        color-mix(in srgb, var(--accent, #2563EB) 55%, #FFFFFF)
    );
    box-shadow: 0 6px 14px color-mix(in srgb, var(--accent, #2563EB) 35%, transparent);
}
.card-head .title { font-size: 1.15rem; font-weight: 700; color: var(--mi-text, #0F172A); line-height: 1.25; }
.card-head .desc  { font-size: .95rem; color: var(--mi-text-secondary, #64748B); margin-top: 2px; }

/* ---------- section label ---------- */
.sec-label {
    display: flex; align-items: center; gap: 10px;
    margin: 1.1rem 0 .55rem;
    font-size: .85rem; font-weight: 700;
    letter-spacing: 1.2px; text-transform: uppercase;
    color: var(--mi-text-secondary, #475569);
}
.sec-label::after {
    content: ""; flex: 1; height: 1px;
    background: linear-gradient(90deg, var(--mi-border, #CBD5E1), transparent);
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
        var(--accent, #2563EB),
        color-mix(in srgb, var(--accent, #2563EB) 70%, #000000)
    );
    box-shadow: 0 6px 14px color-mix(in srgb, var(--accent, #2563EB) 35%, transparent);
    transition: filter .15s ease, transform .15s ease, box-shadow .15s ease;
}
[data-testid="stColumn"]:has(.btn-col) button,
[data-testid="stColumn"]:has(.btn-col) button p {
    color: #FFFFFF;
    font-size: 1rem;
    font-weight: 600;
}
[data-testid="stColumn"]:has(.btn-col) button:hover {
    filter: brightness(1.08);
    transform: translateY(-1px);
    box-shadow: 0 10px 20px color-mix(in srgb, var(--accent, #2563EB) 40%, transparent);
}
[data-testid="stColumn"]:has(.btn-col) button:active { transform: translateY(0); }
[data-testid="stElementContainer"]:has(.btn-col) {
    display: none;
}

/* ---------- checkbox / alerts ---------- */
[class*="st-key-card_"] [data-testid="stCheckbox"] p {
    font-size: .95rem; font-weight: 600; color: var(--mi-text-secondary, #334155);
}
[data-testid="stAlert"] { border-radius: 12px; font-size: 1rem; }
</style>
"""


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