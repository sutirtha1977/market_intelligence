"""Cached reads shared by the pages.

Stored data changes only when an operation in this app writes it. Every
operation calls `clear_market_caches()`, so cached values never outlive a
refresh made here; the TTLs only bound staleness from outside writers.
"""

import pandas as pd
import streamlit as st

from config.db_config import stored_decimals
from services.market import (
    global_market_service,
    price_history_service,
    session_service,
    today_service,
)
from services.nse import nse_overview_service
from services.signals import signal_metrics, signals_data_service
from services.symbol import symbol_query_service

TTL = "15m"
HISTORY_ENTRIES = 200  # bounds memory for per-symbol history

today_snapshot = st.cache_data(ttl=TTL, show_spinner="Reading stored prices...")(
    today_service.get_today_snapshot
)
global_market_table = st.cache_data(ttl=TTL, show_spinner="Reading market prices...")(
    global_market_service.get_market_table
)
index_overview = st.cache_data(ttl=TTL, show_spinner="Reading index history...")(
    nse_overview_service.get_index_overview
)
index_srt_history = st.cache_data(ttl=TTL, show_spinner=False, max_entries=HISTORY_ENTRIES)(
    nse_overview_service.get_index_srt_history
)
index_crossovers = st.cache_data(ttl=TTL, show_spinner="Looking for crossovers...")(
    nse_overview_service.fetch_index_rsi_crossovers
)
index_monthly_returns = st.cache_data(ttl=TTL, show_spinner="Working out monthly returns...")(
    nse_overview_service.get_index_monthly_returns
)
directory_overview = st.cache_data(ttl=TTL, show_spinner=False)(
    symbol_query_service.get_directory_overview
)
symbol_page = st.cache_data(ttl=TTL, show_spinner=False, max_entries=HISTORY_ENTRIES)(
    symbol_query_service.get_symbol_page
)
symbol_details = st.cache_data(
    ttl=TTL, show_spinner="Reading the company profile...", max_entries=HISTORY_ENTRIES
)(
    symbol_query_service.get_symbol_details
)
active_symbols = st.cache_data(ttl=TTL, show_spinner=False)(
    symbol_query_service.list_active_symbols
)
price_history = st.cache_data(
    ttl=TTL, show_spinner="Loading price history...", max_entries=HISTORY_ENTRIES
)(price_history_service.fetch_price_history)
price_history_around = st.cache_data(
    ttl=TTL, show_spinner="Loading price history...", max_entries=HISTORY_ENTRIES
)(price_history_service.fetch_price_history_around)


recent_closes = st.cache_data(ttl=TTL, show_spinner=False, max_entries=HISTORY_ENTRIES)(
    price_history_service.fetch_recent_closes
)


@st.cache_data(ttl=TTL, show_spinner="Loading signals...")
def scanner_signals(asset_type: str) -> pd.DataFrame:
    """One market's signals with their derived metrics, computed once per load."""
    return signal_metrics.add_signal_metrics(
        signals_data_service.fetch_scanner_signals_with_latest_data(asset_type),
        stored_decimals(asset_type),
    )


@st.cache_data(ttl="1h", show_spinner=False)
def upcoming_holidays() -> list[dict]:
    """Next stored NSE holidays."""
    return session_service.get_upcoming_holidays()


def market_session() -> session_service.MarketSession:
    """Current session, holiday aware. Works without a database connection."""
    try:
        holidays = {row["holiday_date"] for row in upcoming_holidays()}
    except Exception:
        holidays = set()  # the header must render even when the database is down
    return session_service.get_market_session(holidays)


def clear_market_caches() -> None:
    """Drop every cached read after an operation changes stored data."""
    st.cache_data.clear()


def to_csv(frame: pd.DataFrame) -> bytes:
    """CSV bytes for a download button."""
    return frame.to_csv(index=False).encode("utf-8")
