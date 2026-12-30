"""Market Status: whether NSE markets are open, and what institutions traded."""

from datetime import datetime
from html import escape

import streamlit as st

from config.logger import log
from core.components import empty_state, title_html
from operations.common.queries import upcoming_holidays
from operations.market_status.movers_view import CACHED, show_breadth, show_stocks
from services.market import nse_status_service as nse
from services.market.session_service import IST

# Short caches keep the number of requests to NSE low.
_status = st.cache_data(ttl="2m", show_spinner="Asking NSE...")(nse.get_market_status)
_activity = st.cache_data(ttl="15m", show_spinner="Asking NSE...")(nse.get_fii_dii_activity)

@st.cache_data(ttl="15m", show_spinner="Looking for the latest FII statistics...")
def _stats(today, holidays):
    return nse.get_fii_stats(today, set(holidays))


def _load(label: str, read, *args):
    """The data, or None after showing why it is missing."""
    try:
        return read(*args)
    except ModuleNotFoundError as exc:
        empty_state(f"{label} needs a package",
                    f"Install it with: pip install -r requirements.txt (missing {exc.name}).",
                    "extension_off")
    except Exception as exc:
        log(f"{label} could not be read: {exc}", "error")
        empty_state(f"{label} is not available",
                    f"{exc}. Wait a few minutes, then select Refresh.", "cloud_off")
    return None


# Names NSE sends that do not read well as they are.
MARKET_NAMES = {"currencyfuture": "Currency futures"}
# The four totals in the FII file; every other row is a contract inside one of them.
TOTALS = ("INDEX FUTURES", "INDEX OPTIONS", "STOCK FUTURES", "STOCK OPTIONS")


def _tone(value: float | None) -> str:
    return "flat" if not value else "up" if value > 0 else "down"


def _signed(value: float | None) -> str:
    return "—" if value is None else f"{value:+,.2f}"


def _amount(value: float | None, decimals: int = 2) -> str:
    return "—" if value is None else f"{value:,.{decimals}f}"


def _status_cards(rows: list[dict]) -> str:
    """One chip per market segment, in a single line."""
    chips = []
    for row in rows:
        status = row["status"] or "—"
        status = "Closed" if status.lower() == "close" else status
        state = "open" if status.lower() == "open" else "shut"
        name = MARKET_NAMES.get(row["market"], row["market"])
        chips.append(
            f'<div class="seg {state}"><i></i><span>{escape(name)}</span>'
            f"<b>{escape(status)}</b></div>"
        )
    return f'<div class="mi-segments" aria-label="Market status">{"".join(chips)}</div>'


def _market_status() -> None:
    rows = _load("Market status", _status)
    if rows:
        st.html(_status_cards(rows))
    elif rows is not None:
        empty_state("No market status", "NSE returned an empty list.", "cloud_off")


def _flow_card(row: dict, scale: float) -> str:
    bars = "".join(
        f'<div class="bar {key}"><span>{label}</span>'
        f'<em><i style="width:{(row[key] or 0) / scale * 100:.1f}%"></i></em>'
        f"<b>{_amount(row[key])}</b></div>"
        for key, label in (("buy", "Bought"), ("sell", "Sold"))
    )
    net = row["net"]
    verdict = {"up": "Net buyers", "down": "Net sellers", "flat": "No net flow"}[_tone(net)]
    return (
        f'<div class="card {_tone(net)}"><div class="who"><span>{escape(row["category"] or "—")}</span>'
        f'<span class="tag">{verdict}</span></div>'
        f'<div class="net">{_signed(net)}<small> ₹ cr net</small></div>{bars}</div>'
    )


def _fii_dii() -> None:
    heading = st.empty()
    rows = _load("FII and DII activity", _activity)
    day = rows[0]["date"] if rows else None
    heading.html(title_html("FII and DII activity", f"Cash market, {day}" if day else "Cash market"))
    if not rows:
        return
    scale = max((v for r in rows for v in (r["buy"], r["sell"]) if v), default=1)
    ordered = sorted(rows, key=lambda r: not (r["category"] or "").startswith("FII"))
    st.html(f'<div class="mi-flows">{"".join(_flow_card(r, scale) for r in ordered)}</div>')


def _net(row: dict) -> float:
    return row["Buy (₹ cr)"] - row["Sell (₹ cr)"]


def _summary_tiles(rows: list[dict]) -> str:
    tiles = ""
    for row in (r for r in rows if r["Instrument"] in TOTALS):
        interest = _amount(row["Open interest (₹ cr)"])
        tiles += (
            f'<div class="tile {_tone(_net(row))}"><span>{row["Instrument"].capitalize()}, net ₹ cr</span>'
            f"<b>{_signed(_net(row))}</b><small>Open interest ₹ {interest} cr</small></div>"
        )
    return f'<div class="mi-tiles-net">{tiles}</div>' if tiles else ""


def _stats_table(rows: list[dict]) -> str:
    heads = ("Instrument", "Buy contracts", "Buy ₹ cr", "Sell contracts", "Sell ₹ cr",
             "Net ₹ cr", "OI contracts", "OI ₹ cr")
    body = []
    for row in rows:
        kind = "total" if row["Instrument"] in TOTALS else "part"
        net = _net(row)
        body.append(
            f'<tr class="{kind}"><th scope="row">{escape(row["Instrument"])}</th>'
            f"<td>{_amount(row['Buy contracts'], 0)}</td><td>{_amount(row['Buy (₹ cr)'])}</td>"
            f"<td>{_amount(row['Sell contracts'], 0)}</td><td>{_amount(row['Sell (₹ cr)'])}</td>"
            f'<td class="{_tone(net)}">{_signed(net)}</td>'
            f"<td>{_amount(row['Open interest contracts'], 0)}</td>"
            f"<td>{_amount(row['Open interest (₹ cr)'])}</td></tr>"
        )
    header = "".join(f'<th scope="col">{h}</th>' for h in heads)
    return (
        '<div class="mi-table framed"><table aria-label="FII derivatives statistics">'
        f'<thead><tr>{header}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
    )


def _fii_statistics() -> None:
    today = datetime.now(IST).date()
    try:
        holidays = tuple(row["holiday_date"] for row in upcoming_holidays())
    except Exception:
        holidays = ()
    # Holidays already past are not in that list; a missing file moves on to the day before.
    heading = st.empty()
    result = _load("FII derivatives statistics", _stats, today, holidays)
    note = f"{result['date']:%d %b %Y}" if result else ""
    heading.html(title_html("FII derivatives statistics", note))
    if not result:
        return
    if result["date"] != today:
        st.caption(f"NSE has no file for {today:%d %b %Y}, so this is the latest one found.")
    st.html(_summary_tiles(result["rows"]))
    with st.expander("All contracts", icon=":material/table_rows:"):
        st.html(_stats_table(result["rows"]))
        st.caption("Net is the buy amount minus the sell amount.")


def _refresh() -> None:
    for cached in (_status, _activity, _stats, *CACHED):
        cached.clear()


def handle_status_operations() -> None:
    with st.container(key="panel_status_market"):
        chips, action = st.columns([8, 1], vertical_alignment="center")
        with chips:
            _market_status()
        with action:
            # A callback clears the caches before anything above is read again.
            st.button("Refresh", icon=":material/refresh:", on_click=_refresh, width="stretch")
    breadth, flows = st.columns([1.35, 1], gap="medium")
    with breadth, st.container(key="panel_status_breadth", height="stretch"):
        show_breadth()
    with flows, st.container(key="panel_status_activity", height="stretch"):
        _fii_dii()
    with st.container(key="panel_status_stocks"):
        show_stocks()
    with st.container(key="panel_status_stats"):
        _fii_statistics()
