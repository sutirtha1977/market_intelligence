"""Headline prices and the biggest movers in each global market."""

import streamlit as st

from config.db_config import COMMODITY, CRYPTO, FOREX, GLOBAL_INDEX
from core.components import empty_state, stat_strip
from operations.common.market_summary import headline, mover_panels, period_switch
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
        st.error(f"Global market data could not be read. {exc}")
        return
    if all(frame.empty for frame in frames.values()):
        empty_state(
            "No global market prices stored yet",
            "Update Yahoo Finance prices in System admin to load them.",
            "public",
        )
        return
    stat_strip([headline(label, frames[key], symbol) for label, key, symbol in HEADLINES])
    mover_panels(
        {label: frames[key] for label, key in MARKETS.items()},
        period_switch("global_period"),
        "global",
    )
