"""Reusable interface components. All text is escaped here.

Pages compose these instead of writing their own HTML or CSS.
"""

import traceback
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any, Literal

import streamlit as st

from config.logger import clear_log, log
from core.tokens import css_variables
from services.market.session_service import MarketSession

_STYLESHEET = Path(__file__).with_name("theme.css")

Tone = Literal["", "up", "down"]


def apply_theme(section: str) -> None:
    """Publish theme variables and the application stylesheet."""
    st.html(css_variables(section))
    st.html(_STYLESHEET)


# ---------------------------------------------------------------- page furniture

def icon(name: str) -> str:
    """Material Symbol markup. The font ships with Streamlit."""
    return f'<span class="mi-icon" aria-hidden="true">{escape(name)}</span>'


@st.fragment(run_every="60s")
def page_header(
    title: str,
    subtitle: str,
    icon_name: str,
    get_session: Callable[[], MarketSession],
) -> None:
    """Page title with the NSE session status, which updates every minute."""
    session = get_session()
    st.html(
        f'<header class="mi-header"><div class="mark">{icon(icon_name)}</div>'
        f'<div class="copy"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>'
        f'<div class="mi-session {session.state}"><b>{escape(session.label)}</b>'
        f"<div>{session.now:%a %d %b %Y, %H:%M} IST</div></div></header>"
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
    """In-page view selector. Exactly one option is always selected."""
    return st.segmented_control(
        label, options, default=options[0], required=True,
        key=key, label_visibility="collapsed",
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
