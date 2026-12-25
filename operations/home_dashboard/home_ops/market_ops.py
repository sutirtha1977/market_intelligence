"""Key-rate strip: India VIX, USD/INR, gold and the next NSE holiday."""

from datetime import datetime
from typing import Any

import streamlit as st

from core.components import Stat, format_price, signed_tone, stat_strip
from operations.common.queries import market_snapshot, upcoming_holidays
from services.market.session_service import IST


def _vix_stat(vix: dict[str, Any] | None) -> Stat:
    if not vix:
        return Stat("India VIX", "—", "Run the VIX steps in System admin")
    change = vix["vix_change"]
    parts = [f"{change:+.2f}"] if change is not None else []
    if vix["vix_regime"]:
        signal = (vix["vix_signal"] or "").replace("-", " ").lower()
        parts.append(f"{vix['vix_regime'].lower()} regime, {signal}")
    return Stat("India VIX", f"{vix['vix']:.2f}", ", ".join(parts))


def _quote_stat(label: str, prefix: str, quote: dict[str, Any] | None) -> Stat:
    if not quote or quote["value"] is None:
        return Stat(label, "—", "Update its price data in System admin")
    change = quote["pct_change"]
    return Stat(
        label,
        f"{prefix}{format_price(quote['value'])}",
        f"{change:+.2f}% on {quote['date']:%d %b}" if change is not None else "",
        note_tone=signed_tone(change),
    )


def _holiday_stat() -> Stat:
    try:
        holidays = upcoming_holidays()
    except Exception:
        holidays = []
    if not holidays:
        return Stat("Next NSE holiday", "—", "Update the exchange calendar")
    holiday = holidays[0]
    days = (holiday["holiday_date"] - datetime.now(IST).date()).days
    distance = {0: "Today", 1: "Tomorrow"}.get(days, f"In {days} days")
    return Stat(
        "Next NSE holiday",
        holiday["holiday_name"],
        f"{distance}, {holiday['holiday_date']:%a %d %b %Y}",
    )


def render_key_rates() -> None:
    """One strip fed by the shared market snapshot."""
    try:
        snapshot = market_snapshot()
    except Exception:
        st.error(
            "Market data could not be read. Check that PostgreSQL is running and "
            "that .env has the right connection settings.",
            icon=":material/database_off:",
        )
        return
    stat_strip([
        _vix_stat(snapshot["vix"]),
        _quote_stat("USD/INR", "₹", snapshot["usd_inr"]),
        _quote_stat("Gold", "$", snapshot["gold"]),
        _holiday_stat(),
    ])
