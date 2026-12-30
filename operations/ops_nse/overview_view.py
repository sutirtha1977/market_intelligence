"""NSE overview: headline indices, then every index ranked by colour."""

import streamlit as st

from config.db_config import NSE_INDEX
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

VIX = "India VIX"
# Card label, stored symbol.
HEADLINES = (
    ("Nifty 50", "Nifty 50"),
    ("Nifty Next 50", "Nifty Next 50"),
    ("Nifty Bank", "Nifty Bank"),
    ("Nifty IT", "Nifty IT"),
    ("Nifty Midcap 100", "NIFTY MIDCAP 100"),
    (VIX, VIX),
)
# Panel order. Groups not listed here follow alphabetically.
SECTORS = "Sectoral Index"
GROUPS = (SECTORS, "Broad Market Index", "Derivative Index")
TITLES = {SECTORS: "Sectors", "Broad Market Index": "Broad market", "Derivative Index": "Derivative indices"}


def display_nse_overview() -> None:
    try:
        frame = global_market_table(NSE_INDEX)
    except Exception as exc:
        load_error("Index data", exc)
        return
    if frame.empty:
        empty_state(
            "No index prices stored yet",
            "Run the daily NSE update in System admin to load them.",
            "monitoring",
        )
        return
    ranked = frame[frame["symbol"] != VIX]  # a volatility gauge, not an index to rank
    sectors = ranked[ranked["group"] == SECTORS]
    period = pulse_heading(sectors if len(sectors) > 1 else ranked, "nse_period")
    lines = trends(NSE_INDEX, frame, [symbol for _, symbol in HEADLINES])
    card_row([
        headline_card(label, frame, symbol, lines.get(symbol.upper(), []), toned=symbol != VIX)
        for label, symbol in HEADLINES
    ])

    present = set(ranked["group"])
    groups = [g for g in GROUPS if g in present] + sorted(present - set(GROUPS))
    for number, group in enumerate(groups):
        with st.container(key=f"panel_nse_{number}"):
            market_panel(TITLES.get(group, group), ranked[ranked["group"] == group], period)
