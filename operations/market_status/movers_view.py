"""Market breadth, movers, most active and 52-week panels on Market Status."""

from html import escape

import streamlit as st

from config.logger import log
from core.components import empty_state, title_html
from operations.ops_symbols.profile_format import format_large
from services.market import nse_movers_service as nse

SHOWN = 10
GROUPS = {
    "allSec": "All securities", "NIFTY": "Nifty 50", "BANKNIFTY": "Bank Nifty",
    "NIFTYNEXT50": "Next 50", "FOSec": "F&O stocks", "SecGtr20": "Above ₹20",
    "SecLwr20": "Below ₹20",
}
HEADLINE_INDICES = (
    "NIFTY 50", "NIFTY NEXT 50", "NIFTY 500", "NIFTY BANK", "NIFTY IT",
    "NIFTY MIDCAP 100", "NIFTY SMALLCAP 100",
)

_breadth = st.cache_data(ttl="2m", show_spinner="Asking NSE...")(nse.get_breadth)
_gainers = st.cache_data(ttl="2m", show_spinner="Asking NSE...")(nse.get_top_gainers)
_losers = st.cache_data(ttl="2m", show_spinner="Asking NSE...")(nse.get_top_losers)
_active = st.cache_data(ttl="2m", show_spinner="Asking NSE...")(nse.get_most_active)
_year = st.cache_data(ttl="5m", show_spinner="Asking NSE...")(nse.get_52week)
CACHED = (_breadth, _gainers, _losers, _active, _year)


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


def _tone(value: float | None) -> str:
    return "" if not value else "up" if value > 0 else "down"


def _text(value: float | None, form: str) -> str:
    return "—" if value is None else form.format(value)


def _bar(row: dict) -> str:
    return (
        f'<div class="bar"><i class="a" style="flex:{row["advances"]}"></i>'
        f'<i class="u" style="flex:{row["unchanged"]}"></i>'
        f'<i class="d" style="flex:{row["declines"]}"></i></div>'
    )


def breadth_html(rows: list[dict]) -> str:
    """The broadest index large, then the other headline indices one per line."""
    headline = [r for name in HEADLINE_INDICES for r in rows if r["name"] == name] or rows[:8]
    lead = next((r for r in headline if r["name"] == "NIFTY 500"), headline[0])
    body = (
        f'<div class="lead"><div class="count"><span class="up"><b>{lead["advances"]:,}</b> up</span>'
        f'<em>{escape(lead["name"])}, {lead["unchanged"]:,} unchanged</em>'
        f'<span class="down"><b>{lead["declines"]:,}</b> down</span></div>{_bar(lead)}</div>'
    )
    for row in (r for r in headline if r is not lead):
        body += (
            f'<div class="line"><span>{escape(row["name"])}</span>'
            f'<b class="up">{row["advances"]:,}</b>{_bar(row)}'
            f'<b class="down">{row["declines"]:,}</b></div>'
        )
    return f'<div class="mi-breadth">{body}</div>'


def movers_html(rows: list[dict], columns: tuple[tuple[str, str], ...]) -> str:
    """A ranked list: symbol, then each (heading, field) column."""
    def cell(row: dict, field: str) -> str:
        value = row[field]
        if field == "change":
            return f'<td><em class="{_tone(value)}">{_text(value, "{:+.2f}%")}</em></td>'
        if field == "price":
            return f"<td>{_text(value, '{:,.2f}')}</td>"
        return f"<td>{'—' if value is None else format_large(value)}</td>"

    head = "".join(f"<th>{heading}</th>" for heading, _ in columns)
    body = "".join(
        f"<tr><th><span class=\"rank\">{i}</span>{escape(row['symbol'])}</th>"
        + "".join(cell(row, field) for _, field in columns) + "</tr>"
        for i, row in enumerate(rows[:SHOWN], start=1)
    )
    return (f'<div class="mi-table"><table><thead><tr><th>Symbol</th>{head}</tr></thead>'
            f"<tbody>{body}</tbody></table></div>")


PLAIN = (("Price", "price"), ("Change", "change"))


def _list(title: str, rows: list[dict] | None, columns=PLAIN, note: str = "") -> None:
    if title:
        st.html(title_html(title, note))
    if rows:
        st.html(movers_html(rows, columns))
    elif rows is not None:
        empty_state("No stocks", "NSE returned an empty list.", "check_circle")


def show_breadth() -> None:
    st.html(title_html("Market breadth", "Stocks up and down"))
    rows = _load("Market breadth", _breadth)
    if rows:
        st.html(breadth_html(rows))


def _leaders(options) -> None:
    gainers = _load("Top gainers", _gainers)
    losers = _load("Top losers", _losers)
    groups = sorted(
        gainers or losers or {},
        key=lambda g: list(GROUPS).index(g) if g in GROUPS else len(GROUPS),
    )
    if not groups:
        return
    group = options.selectbox(
        "Group", groups, format_func=lambda g: GROUPS.get(g, g),
        key="status_movers_group", label_visibility="collapsed", width=190,
    )
    left, right = st.columns(2, gap="medium")
    with left:
        _list("Top gainers", None if gainers is None else gainers.get(group, []))
    with right:
        _list("Top losers", None if losers is None else losers.get(group, []))


def _active_list(options) -> None:
    by = options.segmented_control(
        "Ranked by", ["volume", "value"], default="volume", required=True,
        key="status_active_by", format_func=lambda b: f"By {b}", label_visibility="collapsed",
    )
    columns = (*PLAIN, ("Volume", "volume"), ("Value (₹)", "value"))
    _list("", _load("Most active", _active, by), columns)


def _year_lists(options) -> None:
    left, right = st.columns(2, gap="medium")
    for column, kind in ((left, "high"), (right, "low")):
        with column:
            title = f"New 52-week {kind}s"
            heading = st.empty()
            rows = _load(title, _year, kind)
            heading.html(title_html(title, "" if rows is None else f"{len(rows):,} stocks"))
            biggest = None if rows is None else sorted(rows, key=lambda r: -abs(r["change"] or 0))
            _list("", biggest)


VIEWS = {"Gainers and losers": _leaders, "Most active": _active_list, "52-week": _year_lists}


def show_stocks() -> None:
    """One panel for the stock lists; only the list on screen is requested from NSE."""
    with st.container(horizontal=True, horizontal_alignment="distribute",
                      vertical_alignment="center"):
        view = st.segmented_control(
            "Show", list(VIEWS), default=next(iter(VIEWS)), required=True,
            key="status_stock_view", label_visibility="collapsed",
        )
        options = st.container(width="content")
    VIEWS[view](options)
