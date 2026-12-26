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


def breadth_html(rows: list[dict]) -> str:
    headline = [r for name in HEADLINE_INDICES for r in rows if r["name"] == name]
    body = ""
    for row in (headline or rows[:8]):
        up, flat, down = row["advances"], row["unchanged"], row["declines"]
        body += (
            f'<div class="line"><span>{escape(row["name"])}</span><b class="up">{up:,}</b>'
            f'<div class="bar"><i class="a" style="flex:{up}"></i><i class="u" style="flex:{flat}">'
            f'</i><i class="d" style="flex:{down}"></i></div><b class="down">{down:,}</b></div>'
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
        f"<tr><th><span>{i}</span>{escape(row['symbol'])}</th>"
        + "".join(cell(row, field) for _, field in columns) + "</tr>"
        for i, row in enumerate(rows[:SHOWN], start=1)
    )
    return (f'<div class="mi-ranked"><table><thead><tr><th>Symbol</th>{head}</tr></thead>'
            f"<tbody>{body}</tbody></table></div>")


PLAIN = (("Price", "price"), ("Change", "change"))


def _list(title: str, rows: list[dict] | None, columns=PLAIN, note: str = "") -> None:
    st.html(title_html(title, note))
    if rows:
        st.html(movers_html(rows, columns))
    elif rows is not None:
        empty_state("No stocks", "NSE returned an empty list.", "check_circle")


def _breadth_panel() -> None:
    st.html(title_html("Market breadth", "Stocks up and down, by index"))
    rows = _load("Market breadth", _breadth)
    if rows:
        st.html(breadth_html(rows))


def _movers_panel() -> None:
    heading = st.empty()
    gainers = _load("Top gainers", _gainers)
    losers = _load("Top losers", _losers)
    heading.html(title_html("Gainers and losers", "Today's leaders"))
    groups = [g for g in (gainers or losers or {})]
    if not groups:
        return
    groups.sort(key=lambda g: list(GROUPS).index(g) if g in GROUPS else len(GROUPS))
    group = st.segmented_control(
        "Group", groups, default=groups[0], format_func=lambda g: GROUPS.get(g, g),
        key="status_movers_group", label_visibility="collapsed",
    ) or groups[0]
    left, right = st.columns(2, gap="medium")
    with left:
        _list("Top gainers", None if gainers is None else gainers.get(group, []))
    with right:
        _list("Top losers", None if losers is None else losers.get(group, []))


def _active_panel() -> None:
    with st.container(horizontal=True, horizontal_alignment="distribute",
                      vertical_alignment="center"):
        st.html(title_html("Most active"), width="content")
        by = st.segmented_control(
            "Ranked by", ["volume", "value"], default="volume", key="status_active_by",
            format_func=lambda b: f"By {b}", label_visibility="collapsed",
        ) or "volume"
    rows = _load("Most active", _active, by)
    if rows:
        columns = (*PLAIN, ("Volume", "volume"), ("Value (₹)", "value"))
        st.html(movers_html(rows, columns))
    elif rows is not None:
        empty_state("No stocks", "NSE returned an empty list.", "check_circle")


def _year_panel() -> None:
    left, right = st.columns(2, gap="medium")
    for column, kind in ((left, "high"), (right, "low")):
        with column:
            title = f"New 52-week {kind}s"
            heading = st.empty()
            rows = _load(title, _year, kind)
            heading.html(title_html(title, "" if rows is None else f"{len(rows):,} stocks"))
            if rows:
                biggest = sorted(rows, key=lambda r: -abs(r["change"] or 0))
                st.html(movers_html(biggest, PLAIN))
            elif rows is not None:
                empty_state("No stocks", "NSE returned an empty list.", "check_circle")


def show_movers() -> None:
    for key, panel in (("breadth", _breadth_panel), ("movers", _movers_panel),
                       ("active", _active_panel), ("year", _year_panel)):
        with st.container(key=f"panel_status_{key}"):
            panel()
