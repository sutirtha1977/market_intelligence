"""Global overview: headline prices, then every market ranked by colour."""

import streamlit as st

from config.db_config import COMMODITY, CRYPTO, FOREX, GLOBAL_INDEX
from core.components import (
    empty_state,
    load_error,
)
from operations.common.market_summary import (
    card_row,
    headline_card,
    market_panel,
    pulse_heading,
    trends,
)
from operations.common.queries import global_market_table
from services.market.global_market_service import MARKETS

# Label, market, symbol.
HEADLINES = (
    ("S&P 500", GLOBAL_INDEX, "^GSPC"),
    ("Nasdaq 100", GLOBAL_INDEX, "^NDX"),
    ("Gold", COMMODITY, "GC=F"),
    ("Crude oil WTI", COMMODITY, "CL=F"),
    ("USD/INR", FOREX, "USDINR=X"),
    ("Bitcoin", CRYPTO, "BTC-USD"),
)


def display_global_overview() -> None:
    try:
        frames = {key: global_market_table(key) for key in MARKETS.values()}
    except Exception as exc:
        load_error("Global market data", exc)
        return
    if all(frame.empty for frame in frames.values()):
        empty_state(
            "No global market prices stored yet",
            "Update Yahoo Finance prices in System admin to load them.",
            "public",
        )
        return

    period = pulse_heading(frames[GLOBAL_INDEX], "global_period")
    lines = {}
    for key in {key for _, key, _ in HEADLINES}:
        lines |= trends(key, frames[key], [s for _, k, s in HEADLINES if k == key])
    card_row([
        headline_card(label, frames[key], symbol, lines.get(symbol.upper(), []))
        for label, key, symbol in HEADLINES
    ])

    columns = st.columns([1.6, 1], gap="medium")
    sides = {GLOBAL_INDEX: 0, COMMODITY: 1, FOREX: 1, CRYPTO: 0}
    for label, key in MARKETS.items():
        with columns[sides[key]], st.container(key=f"panel_global_{key}"):
            market_panel(label, frames[key], period)
