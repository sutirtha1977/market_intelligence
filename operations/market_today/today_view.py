"""Market View: India and global markets on one screen."""

from datetime import datetime
from html import escape
from typing import Any
from urllib.parse import quote

import streamlit as st

from core.components import format_price, section_title, signed_tone
from operations.common.queries import today_snapshot, upcoming_holidays
from operations.market_today.news_ops import render_news
from services.market.session_service import IST
from services.market.today_service import INSTRUMENTS, MOVER_GROUPS, trading_days_before

NEWS_ON_PAGE = 4


def _change(pct: float | None) -> str:
    """Arrow and percentage, so direction never depends on colour alone."""
    if pct is None:
        return "—"
    arrow = "▲ " if pct > 0 else "▼ " if pct < 0 else ""
    return f"{arrow}{pct:+.2f}%"


def _tone_class(value: float | None) -> str:
    tone = signed_tone(value)
    return f" mi-{tone}" if tone else ""


def _latest(quotes: list[dict[str, Any]]):
    return max((q["date"] for q in quotes if q["date"]), default=None)


def _as_of(day) -> str:
    return f"Close of {day:%d %b %Y}" if day else "No prices stored"


def _blank(group: str) -> list[dict[str, Any]]:
    """Placeholders for a group that could not be read."""
    empty = {"date": None, "close": None, "change": None, "pct": None, "history": []}
    return [{"label": label, **empty} for label, _ in INSTRUMENTS[group][1]]


def _spark(history: list[float]) -> str:
    """Trend line as a CSS mask, because st.html strips inline SVG."""
    if len(history) < 2:
        return ""
    low, high = min(history), max(history)
    step = 72 / (len(history) - 1)
    points = " ".join(
        f"{i * step:.1f},{28 - (value - low) / ((high - low) or 1) * 26:.1f}"
        for i, value in enumerate(history)
    )
    image = quote(
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 72 30'>"
        f"<polyline points='{points}' fill='none' stroke='black' stroke-width='1.5'/></svg>"
    )
    return (
        f'<span class="spark{_tone_class(history[-1] - history[0])}" role="img" '
        f'aria-label="Last {len(history)} daily closes" '
        f'style="-webkit-mask-image:url(data:image/svg+xml,{image});'
        f'mask-image:url(data:image/svg+xml,{image})"></span>'
    )


def _holiday_band() -> None:
    try:
        holidays = upcoming_holidays()
    except Exception:
        holidays = []
    if not holidays:
        st.html('<div class="mi-panel mi-holiday"><span>Next NSE holiday: update the exchange '
                "calendar in System admin</span></div>")
        return
    today = datetime.now(IST).date()
    holiday = holidays[0]
    day = holiday["holiday_date"]
    days = (day - today).days
    distance = {0: "Today", 1: "Tomorrow"}.get(days, f"{days} days away")
    sessions = trading_days_before(today, day, {row["holiday_date"] for row in holidays})
    detail = f"{sessions} trading days before it" if days else "NSE is closed"
    name = f"{escape(holiday['holiday_name'])}, {day:%a %d %b %Y}"
    st.html(
        '<div class="mi-panel mi-holiday">'
        f"<div><span>Next NSE holiday</span> <b>{name}</b></div>"
        f"<div><b>{distance}</b> <span>{detail}</span></div></div>"
    )


def _vix_badge(vix: dict[str, Any] | None, card_date) -> str:
    """Stored regime and signal, dated when they differ from the price below."""
    if not vix:
        return "<b>—</b>"
    text = ", ".join(escape(vix[key]) for key in ("vix_regime", "vix_signal") if vix[key]) or "—"
    older = f" ({vix['date']:%d %b})" if card_date and vix["date"] != card_date else ""
    return f"<b>{text}{older}</b>"


def _india(
    quotes: list[dict[str, Any]], srt: dict[str, Any] | None, vix: dict[str, Any] | None
) -> None:
    newest = _latest(quotes)
    cells = []
    for q in quotes:
        badge = ""
        if q["label"] == "Nifty 50":
            value = f"SRT {srt['srt']:.2f}" if srt and srt["srt"] else "SRT —"
            older = f" ({srt['date']:%d %b})" if srt and q["date"] and srt["date"] != q["date"] else ""
            badge = f"<b>{value}{older}</b>"
        if q["label"] == "India VIX":
            badge = _vix_badge(vix, q["date"])
        move = "—" if q["change"] is None else f"{q['change']:+,.2f} ({q['pct']:+.2f}%)"
        arrow = "▲ " if signed_tone(q["change"]) == "up" else "▼ " if signed_tone(q["change"]) else ""
        cells.append(
            f'<div class="cell"><div class="label"><span>{escape(q["label"])}</span>{badge}</div>'
            f'<div class="value">{format_price(q["close"])}</div>'
            f'<div class="foot"><div><div class="move{_tone_class(q["change"])}">{arrow}{move}</div>'
            f'<div class="date">{q["date"]:%d %b %Y}</div></div>{_spark(q["history"])}</div></div>'
            if q["date"] else
            f'<div class="cell"><div class="label"><span>{escape(q["label"])}</span>{badge}</div>'
            '<div class="value">—</div><div class="date">No prices stored</div></div>'
        )
    st.html(
        f'<div class="mi-title"><b>Indian market indicators</b><span>{_as_of(newest)}</span></div>'
        f'<div class="mi-india">{"".join(cells)}</div>'
    )


def _movers(movers: dict[str, dict[str, Any]] | None) -> None:
    groups = []
    for exchange, heading in MOVER_GROUPS.items():
        group = (movers or {}).get(exchange) or {"date": None, "total": 0, "gainers": [], "losers": []}
        lists = []
        for title, key, tone in (("Top gainers", "gainers", "up"), ("Top losers", "losers", "down")):
            rows = "".join(
                f'<div class="row"><span>{escape(item["name"])}</span>'
                f'<span>{format_price(item["close"], 2)}'
                f'<b class="mi-{tone}">{_change(item["pct"])}</b></span></div>'
                for item in group[key]
            ) or '<div class="row"><span>None to show</span></div>'
            lists.append(f'<div><h4 class="mi-{tone}">{title}</h4>{rows}</div>')
        day = group["date"]
        when = f"{group['total']} indices, close of {day:%d %b %Y}" if day else "No prices"
        groups.append(
            f'<div><div class="group"><b>{heading}</b><span>{when}</span></div>'
            f'<div class="lists">{"".join(lists)}</div></div>'
        )
    section_title("NSE top gainers and losers", "1 day")
    st.html(f'<div class="mi-movers">{"".join(groups)}</div>')


def _quote_panel(title: str, quotes: list[dict[str, Any]]) -> None:
    """Name, last price and percentage change only."""
    newest = _latest(quotes)
    rows = []
    for q in quotes:
        # A market that has fallen behind the others shows its own date.
        stale = f"<small>{q['date']:%d %b}</small>" if q["date"] and q["date"] != newest else ""
        tone = signed_tone(q["pct"]) or "flat"
        rows.append(
            f'<tr><td>{escape(q["label"])}{stale}</td><td class="last">{format_price(q["close"])}</td>'
            f'<td><span class="pill {tone}">{_change(q["pct"])}</span></td></tr>'
        )
    section_title(title, _as_of(newest))
    st.html(
        f'<table class="mi-quotes" aria-label="{escape(title)}: last price and 1 day change">'
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def handle_today_operations() -> None:
    try:
        data = today_snapshot()
    except Exception:
        data = {}
        st.error(
            "Market data could not be read. Check that PostgreSQL is running and "
            "that .env has the right connection settings.",
            icon=":material/database_off:",
        )

    def group(name: str) -> list[dict[str, Any]]:
        return data.get(name) or _blank(name)

    _holiday_band()
    _india(group("india"), data.get("srt"), data.get("vix"))
    with st.container(key="panel_today_movers"):
        _movers(data.get("movers"))

    world, commodities, money, news = st.columns([1.2, 1, 1, 1.1], gap="small")
    with world, st.container(key="panel_today_global"):
        _quote_panel("Global indices", group("global"))
    with commodities, st.container(key="panel_today_commodities"):
        _quote_panel("Commodities", group("commodities"))
    with money, st.container(key="panel_today_money"):
        _quote_panel("Currency and crypto", group("forex") + group("crypto"))
    with news, st.container(key="panel_today_news"):
        render_news(NEWS_ON_PAGE)
