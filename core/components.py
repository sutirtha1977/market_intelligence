"""Reusable interface components. All text is escaped here.

Pages compose these instead of writing their own HTML or CSS.
"""

import traceback
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

import streamlit as st

from config.logger import clear_log, log
from core.tokens import css_variables
from services.market.session_service import MarketSession

_STYLESHEET = Path(__file__).with_name("theme.css")

Tone = Literal["", "up", "down"]


def apply_theme() -> None:
    """Publish theme variables and the application stylesheet."""
    st.html(css_variables())
    st.html(_STYLESHEET)


# ---------------------------------------------------------------- page furniture

def icon(name: str) -> str:
    """Material Symbol markup. The font ships with Streamlit."""
    return f'<span class="mi-icon" aria-hidden="true">{escape(name)}</span>'


@dataclass(frozen=True)
class Tick:
    """One instrument on the header tape."""

    label: str
    value: str
    change: float | None = None  # percent
    toned: bool = True  # False where a rise is not good news
    detail: str = ""  # hover text, such as the date of the close


def tape_html(ticks: Sequence[Tick]) -> str:
    """The row of latest closes under the page title."""
    if not ticks:
        return ""
    items = "".join(
        f'<li title="{escape(t.detail)}"><span>{escape(t.label)}</span>'
        f"<b>{escape(t.value)}</b>"
        f'<em class="{signed_tone(t.change) if t.toned else ""}">{move(t.change)}</em></li>'
        for t in ticks
    )
    return f'<ul class="mi-tape" aria-label="Latest stored closes">{items}</ul>'


@st.fragment(run_every="60s")
def page_header(
    title: str,
    subtitle: str,
    get_session: Callable[[], MarketSession],
    get_tape: Callable[[], Sequence[Tick]] | None = None,
) -> None:
    """Title band with the NSE session status, which updates every minute."""
    session = get_session()
    tape = tape_html(get_tape()) if get_tape else ""
    st.html(
        f'<header class="mi-header"><div class="row"><div class="copy">'
        f"<h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>"
        f'<div class="mi-session {session.state}"><b>{escape(session.label)}</b>'
        f"<div>{session.now:%a %d %b %Y, %H:%M} IST</div></div></div>{tape}</header>"
    )


def section_title(title: str, note: str = "") -> None:
    """Heading inside a panel, with optional supporting text."""
    st.html(title_html(title, note))


def title_html(title: str, note: str = "") -> str:
    """Markup for a panel heading."""
    detail = f"<span>{escape(note)}</span>" if note else ""
    return f'<div class="mi-title"><b>{escape(title)}</b>{detail}</div>'


def empty_state(title: str, text: str, icon_name: str = "search") -> None:
    """Explain an empty area and what to do next."""
    st.html(
        f'<div class="mi-empty" role="status">{icon(icon_name)}'
        f"<b>{escape(title)}</b>{escape(text)}</div>"
    )


def view_switch(label: str, options: Sequence[str], key: str) -> str:
    """The views of one page, drawn as tabs. Exactly one is always selected."""
    with st.container(key=f"tabs_{key}"):
        return st.segmented_control(
            label, options, default=options[0], required=True,
            key=key, label_visibility="collapsed",
        )


def load_error(what: str, exc: Exception) -> None:
    """A read that failed: say what, why, and what to do. The detail is logged."""
    log(f"{what} could not be read: {exc}\n{traceback.format_exc()}", "error")
    st.error(
        f"{what} could not be read. Check that PostgreSQL is running, then reload "
        f"the page. Details: {exc}",
        icon=":material/database_off:",
    )


# ---------------------------------------------------------------- figures

@dataclass(frozen=True)
class Stat:
    """One figure in a stat strip. `tone` colours the value, `note_tone` the note."""

    label: str
    value: str
    note: str = ""
    tone: Tone = ""
    note_tone: Tone = ""


def _is_figure(value: str) -> bool:
    return any(c.isdigit() for c in value) or len(value) <= 3


def stat_strip(stats: Sequence[Stat]) -> None:
    """A single band of related figures."""
    cells = []
    for stat in stats:
        size = "" if _is_figure(stat.value) and len(stat.value) <= 16 else " text"
        tone = f" mi-{stat.tone}" if stat.tone else ""
        note_tone = f" mi-{stat.note_tone}" if stat.note_tone else ""
        cells.append(
            f'<div class="mi-stat"><div class="label">{escape(stat.label)}</div>'
            f'<div class="value{size}{tone}" title="{escape(stat.value)}">'
            f"{escape(stat.value)}</div>"
            f'<div class="note{note_tone}">{escape(stat.note)}</div></div>'
        )
    st.html(f'<div class="mi-stats">{"".join(cells)}</div>')


def display_decimals(prices: Iterable[float]) -> int:
    """Decimals to show: 2, or more when the stored prices are finer than that."""
    values = [abs(float(p)) for p in prices if p is not None and p == p]
    if all(abs(v - round(v, 2)) < 1e-9 for v in values):
        return 2
    largest = max(values)
    return 2 if largest >= 1000 else 4 if largest >= 1 else 6


def format_price(value: float | None, decimals: int | None = None) -> str:
    """A price with thousands separators, or a dash when missing."""
    if value is None or value != value:
        return "—"
    return f"{value:,.{display_decimals([value]) if decimals is None else decimals}f}"


def signed_tone(value: float | None) -> Tone:
    """Tone for a signed change; zero and missing values are neutral."""
    if value is None or value != value or value == 0:
        return ""
    return "up" if value > 0 else "down"


def move(value: float | None) -> str:
    """Arrow and percentage, so direction never depends on colour alone."""
    if value is None or value != value:
        return "—"
    arrow = "▲ " if value > 0 else "▼ " if value < 0 else ""
    return f"{arrow}{value:+.2f}%"


def tone_class(value: float | None) -> str:
    """The stylesheet class for a rise or a fall, with its leading space."""
    tone = signed_tone(value)
    return f" mi-{tone}" if tone else ""


def sparkline(history: Sequence[float]) -> str:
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
        f'<span class="spark{tone_class(history[-1] - history[0])}" role="img" '
        f'aria-label="Last {len(history)} daily closes" '
        f'style="-webkit-mask-image:url(data:image/svg+xml,{image});'
        f'mask-image:url(data:image/svg+xml,{image})"></span>'
    )


def pick_row(
    table: Any,
    ids: list,
    *,
    key: str,
    memory: str,
    **options: Any,
) -> int:
    """A list where one row is always selected; returns its position.

    `ids` names the rows. A new order or filter (a new `key`) keeps the row the
    viewer was on, remembered under `memory`, wherever it has moved to.
    """
    default = f"{memory}_default"
    if st.session_state.get(default, ("", 0))[0] != key:
        viewing = st.session_state.get(memory)
        st.session_state[default] = (key, ids.index(viewing) if viewing in ids else 0)
    selection = st.dataframe(
        table,
        hide_index=True,
        row_height=35,
        on_select="rerun",
        selection_mode="single-row-required",
        selection_default={"selection": {"rows": [st.session_state[default][1]]}},
        key=key,
        **options,
    )
    rows = selection.selection.rows
    position = rows[0] if rows and rows[0] < len(ids) else 0
    st.session_state[memory] = ids[position]
    return position


# ---------------------------------------------------------------- operations

def run_button(
    label: str,
    task: Callable[[], Any],
    key: str,
    *,
    icon_name: str = "play_arrow",
    disabled: bool = False,
    primary: bool = True,
    show_error: bool = True,
) -> bool:
    """Run a blocking task behind an overlay. Returns True when it succeeds.

    The overlay stops clicks that would interrupt the running script. Failures
    are logged with a traceback and shown here unless the caller displays them.
    """
    if not st.button(
        label,
        key=key,
        icon=f":material/{icon_name}:",
        type="primary" if primary else "secondary",
        disabled=disabled,
        width="stretch",
    ):
        return False

    overlay = st.empty()
    overlay.html(
        '<div class="mi-busy"></div>'
        '<div class="mi-busy-card" role="status" aria-live="polite"><span></span>'
        f"<div><b>{escape(label)}</b>"
        "<small>Running. Keep this page open until it finishes.</small></div></div>"
    )
    try:
        clear_log()
        task()
        return True
    except Exception as exc:
        log(f"{label} failed: {exc}\n{traceback.format_exc()}", "error")
        if show_error:
            st.error(f"{label} failed. {exc}", icon=":material/error:")
        return False
    finally:
        overlay.empty()
