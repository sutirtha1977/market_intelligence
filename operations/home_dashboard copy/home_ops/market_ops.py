# operations/home_dashboard/home_ops/market_ops.py

# Hero banner + KPI cards (holiday, VIX, USD/INR, Gold) - fed by ONE get_market_data() call.
# All styling lives in core/widgets.py (style_home); HTML is built by core/ui_helpers.py.

import logging
import math
from datetime import date, datetime, time
from typing import Optional
from zoneinfo import ZoneInfo

import streamlit as st

from core.ui_helpers import (
    delta_pill,
    hero_banner,
    kpi_card,
    kpi_grid,
    live_fragment,
    render_html,
    status_pill,
    tag_pill,
)

log = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")
REFRESH_EVERY = "60s"   # clock and market status update; data itself is cached below

# Quote cards after VIX: (key in market data, label, value prefix, icon, icon tone)
_QUOTES = [
    ("USD/INR", "USD/INR", "", "currency-exchange", "cyan"),
    ("GOLD", "Gold", "$", "coin", "gold"),
]


# ----------------------------------------------------------
# SINGLE DATA LOADER
# ----------------------------------------------------------
@st.cache_data(ttl=900, show_spinner=False)   # EOD data, so 15 minutes is plenty
def _load_market_data() -> dict:
    # IMPORTANT: lazy import
    from services.equity.yahoo.yahoo_data_service import get_market_data

    data = get_market_data()
    if not data:
        # get_market_data() returns {} on failure; raising keeps that out of the cache
        raise ValueError("Market data unavailable")
    return data


def _get_market_data() -> dict:
    try:
        return _load_market_data()
    except Exception:
        return {}


# ----------------------------------------------------------
# HELPERS
# ----------------------------------------------------------
def _num(x) -> Optional[float]:
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _greeting(now: datetime) -> str:
    if now.hour < 12:
        return "Good morning"
    if now.hour < 17:
        return "Good afternoon"
    return "Good evening"


def _parse_holiday_date(date_str: str) -> Optional[date]:
    try:
        return datetime.strptime(date_str, "%d %b %Y").date()
    except (TypeError, ValueError):
        return None


def _countdown_text(d: Optional[date], today: date) -> str:
    if d is None:
        return ""
    days = (d - today).days
    if days <= 0:
        return "Today"
    return f"{days} day{'s' if days != 1 else ''} left"


def _market_status(now: datetime, holiday_today: bool) -> tuple[str, str]:
    """Regular NSE equity hours (Mon-Fri). Special sessions are not modelled."""
    if now.weekday() >= 5:
        return "closed", "Market closed · Weekend"
    if holiday_today:
        return "closed", "Market closed · Holiday"

    t = now.time()
    if time(9, 0) <= t < time(9, 15):
        return "pre", "Pre-open session"
    if time(9, 15) <= t <= time(15, 30):
        return "open", "Market open"
    return "closed", "Market closed"


# ----------------------------------------------------------
# VIX
# ----------------------------------------------------------
def _parse_vix(raw):
    """vix_data is a DataFrame: date, vix, vix_change, vix_regime, vix_signal, ...
    Returns {'value', 'change', 'regime'} for the latest row, or None."""
    # IMPORTANT: lazy import
    import pandas as pd

    if not isinstance(raw, pd.DataFrame) or raw.empty:
        return None
    df = raw.sort_values("date") if "date" in raw.columns else raw
    row = df.iloc[-1]
    try:
        value = float(row["vix"])
    except (KeyError, TypeError, ValueError):
        return None

    change = row.get("vix_change")
    regime = row.get("vix_regime")
    signal = row.get("vix_signal")
    parts = [str(x) for x in (regime, signal) if pd.notna(x) and str(x).strip()]

    return {
        "value": value,
        "change": float(change) if pd.notna(change) else None,
        "regime": " • ".join(parts),
    }


def _parse_quote(raw: Optional[dict]):
    """raw = one price row (adj_close, close, pct_price_change, ...) -> {'value','pct'} or None."""
    if not isinstance(raw, dict):
        return None
    value = _num(raw.get("adj_close")) or _num(raw.get("close"))   # adj_close 0 / missing -> close
    if value is None:
        return None
    return {"value": value, "pct": _num(raw.get("pct_price_change"))}


def _direction(delta: Optional[float]) -> str:
    if delta is None or delta == 0:
        return "flat"
    return "down" if delta < 0 else "up"


# ----------------------------------------------------------
# CARDS
# ----------------------------------------------------------
def _hero(now: datetime, status: tuple[str, str]) -> str:
    state, text = status

    right = (
        status_pill(text, state)
        + f'<div class="hm-clock">{now.strftime("%H:%M")}<small>IST</small></div>'
    )

    return hero_banner(
        eyebrow=now.strftime("%A, %d %B %Y"),
        title=_greeting(now),
        subtitle="Here is your market snapshot for today.",
        right_html=right,
    )


def _holiday_card(hol: Optional[dict], today: date) -> str:
    if not hol:
        return kpi_card("Next NSE holiday", "None found", "calendar-event", "amber", small=True)

    d = _parse_holiday_date(hol.get("date"))
    left = _countdown_text(d, today)
    foot = tag_pill(left, "when") + tag_pill(hol.get("date", ""), "pmuted")

    value = hol.get("name", "Holiday")
    if hol.get("day"):
        value = f'{value} ({hol["day"]})'

    return kpi_card("Next NSE holiday", value, "calendar-event", "amber", foot_html=foot, small=True)


def _vix_card(vix: Optional[dict]) -> str:
    if not vix:
        return kpi_card("India VIX", "Unavailable", "activity", "violet", small=True)

    foot = delta_pill(vix["change"]) + tag_pill(vix["regime"])

    return kpi_card(
        "India VIX",
        f'{vix["value"]:.2f}',
        "activity",
        "violet",
        direction=_direction(vix["change"]),
        foot_html=foot,
    )


def _quote_card(label: str, prefix: str, icon: str, tone: str, q: Optional[dict]) -> str:
    if not q:
        return kpi_card(label, "Unavailable", icon, tone, small=True)

    return kpi_card(
        label,
        f'{prefix}{q["value"]:,.2f}',
        icon,
        tone,
        direction=_direction(q["pct"]),
        foot_html=delta_pill(q["pct"], suffix="%"),
    )


# ----------------------------------------------------------
# HEADER SECTION
#   hero banner (greeting, date, market status, clock)
#   KPI row: next holiday | India VIX | USD/INR | Gold
# ----------------------------------------------------------
@live_fragment(REFRESH_EVERY)
def handle_header_section(progress_placeholder=None):
    try:
        data = _get_market_data()

        now = datetime.now(IST)
        today = now.date()

        hol = data.get("next_holiday")
        hol_date = _parse_holiday_date(hol.get("date")) if hol else None
        status = _market_status(now, holiday_today=(hol_date == today))

        cards = [
            _holiday_card(hol, today),
            _vix_card(_parse_vix(data.get("vix_data"))),
            *(
                _quote_card(label, prefix, icon, tone, _parse_quote(data.get(key)))
                for key, label, prefix, icon, tone in _QUOTES
            ),
        ]

        render_html(_hero(now, status))
        st.space("small")
        render_html(kpi_grid(cards))

    except Exception:
        log.exception("Market summary failed")
        st.info("Market summary is temporarily unavailable.")