"""Headline indices and the biggest movers in each NSE index group."""

import streamlit as st

from config.db_config import NSE_INDEX
from core.components import empty_state, stat_strip
from operations.common.market_summary import headline, mover_panels, period_switch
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
GROUPS = ("Broad Market Index", "Sectoral Index", "Derivative Index")


def display_nse_overview() -> None:
    try:
        frame = global_market_table(NSE_INDEX)
    except Exception as exc:
        st.error(f"Index data could not be read. {exc}")
        return
    if frame.empty:
        empty_state(
            "No index prices stored yet",
            "Run the daily NSE update in System admin to load them.",
            "monitoring",
        )
        return
    stat_strip([headline(label, frame, symbol, toned=symbol != VIX) for label, symbol in HEADLINES])

    ranked = frame[frame["symbol"] != VIX]  # a volatility gauge, not an index to rank
    present = set(ranked["group"])
    groups = [g for g in GROUPS if g in present] + sorted(present - set(GROUPS))
    mover_panels(
        {g.removesuffix(" Index"): ranked[ranked["group"] == g] for g in groups},
        period_switch("nse_period"),
        "nse",
    )
