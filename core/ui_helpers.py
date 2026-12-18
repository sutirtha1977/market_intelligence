# core/ui_helpers.py
import traceback
from html import escape
from typing import Any, Callable

import streamlit as st

from config.logger import clear_log
from core.styles import COLOR_MAP, get_color
from core.widgets import style_action_button as inject_button_styles


# ============================================================================
# SESSION STATE / BUSY MANAGEMENT
# ============================================================================

def ensure_busy() -> None:
    """Initialize the operation busy flag."""

    if "busy" not in st.session_state:
        st.session_state.busy = False


# ============================================================================
# ACTION BUTTON
# ============================================================================

def action_button(
    label: str,
    callback: Callable[[], Any],
    color: str | None = None,
    clear_logs_before: bool = True,
    transparent_overlay: bool = False
) -> Any:
    """
    Execute a callback through a styled Streamlit button.

    Existing calling convention is preserved:

        action_button("Run Scanner", run_scanner)

    Returns the callback result when execution succeeds.
    """

    ensure_busy()

    if color is not None:
        inject_button_styles(color, get_color("blue-70", "#1D4ED8"))

    clicked = st.button(
        label,
        disabled=st.session_state.busy,
        key=f"action_button_{label}"
    )

    if not clicked:
        return None

    if st.session_state.busy:
        return None

    overlay = st.empty()
    blocker_class = "market-operation-blocker"
    if transparent_overlay:
        blocker_class += " market-operation-blocker-transparent"
    st.session_state.busy = True

    try:
        with overlay:
            st.html(
                f"""
                <style>
                .market-operation-blocker {{
                    position: fixed;
                    inset: 0;
                    z-index: 2147483647;
                    background: rgba(15, 23, 42, 0.32);
                    backdrop-filter: blur(3px);
                    cursor: wait;
                }}
                .market-operation-blocker-transparent {{
                    background: rgba(15, 23, 42, 0.08);
                    backdrop-filter: none;
                }}
                .market-operation-card {{
                    position: fixed;
                    top: 50%;
                    left: 50%;
                    transform: translate(-50%, -50%);
                    z-index: 2147483647;
                    display: flex;
                    align-items: center;
                    gap: 16px;
                    width: max-content;
                    max-width: calc(100vw - 32px);
                    padding: 22px 26px;
                    border: 1px solid var(--mi-border, {COLOR_MAP["gray-30"]});
                    border-radius: 16px;
                    background: var(--mi-surface, {COLOR_MAP["gray-0"]});
                    color: var(--mi-text, {COLOR_MAP["gray-90"]});
                    box-shadow: 0 20px 50px rgba(15, 23, 42, 0.22);
                    pointer-events: none;
                }}
                .market-operation-spinner {{
                    width: 28px;
                    height: 28px;
                    flex: 0 0 28px;
                    border: 3px solid var(--mi-accent-soft, {COLOR_MAP["blue-100"]});
                    border-top-color: var(--mi-accent, {COLOR_MAP["blue-600"]});
                    border-radius: 50%;
                    animation: market-operation-spin 0.8s linear infinite;
                }}
                .market-operation-copy {{
                    display: grid;
                    gap: 4px;
                }}
                .market-operation-title {{
                    font-size: 16px;
                    font-weight: 650;
                    line-height: 1.3;
                }}
                .market-operation-label {{
                    color: var(--mi-text-secondary, #334155);
                    font-size: 14px;
                    font-weight: 600;
                }}
                .market-operation-hint {{
                    color: var(--mi-text-muted, #64748b);
                    font-size: 13px;
                }}
                @keyframes market-operation-spin {{
                    to {{ transform: rotate(360deg); }}
                }}
                @media (prefers-reduced-motion: reduce) {{
                    .market-operation-spinner {{ animation: none; }}
                }}
                </style>
                <div class="{blocker_class}" aria-hidden="true"></div>
                <div class="market-operation-card" role="status" aria-live="polite">
                    <span class="market-operation-spinner" aria-hidden="true"></span>
                    <div class="market-operation-copy">
                        <div class="market-operation-title">Operation in progress</div>
                        <div class="market-operation-label">{escape(label)}</div>
                        <div class="market-operation-hint">
                            Please keep this page open while the task runs.
                        </div>
                    </div>
                </div>
                """
            )

        if clear_logs_before:
            clear_log()

        result = callback()

        return result

    except Exception as exc:

        st.error(f"Operation failed: {exc}")

        with st.expander("Technical Error Details"):
            st.code(traceback.format_exc())

    finally:
        overlay.empty()
        st.session_state.busy = False

    return None




# ============================================================================
# SESSION MESSAGE
# ============================================================================

def show_message(key: str) -> None:
    """Display a session-state message and clear it afterwards."""

    msg = st.session_state.get(key)

    if not isinstance(msg, str) or not msg.strip():
        return

    if msg.startswith("ERROR"):
        st.error(msg)

    elif msg.startswith("FAILED"):
        st.warning(msg)

    else:
        st.info(msg)

    st.session_state[key] = None


def update_timeframe_progress(
    progress_bar: Any,
    timeframe: str,
    completed: int,
    total: int
) -> None:
    """Display graphical and numerical symbol progress."""

    progress = min(completed / total, 1.0) if total > 0 else 0.0

    progress_bar.progress(
        progress,
        text=(
            f"{timeframe} | "
            f"{completed:,} / {total:,} symbols processed"
        )
    )

from typing import Iterable


# ============================================================================
# LIVE (AUTO-REFRESHING) SECTIONS
# ============================================================================

def live_fragment(run_every: str | float | None = None) -> Callable:
    """
    Decorator: re-run just this section on a timer, without rerunning the page.

        @live_fragment("60s")
        def render_header(): ...

    Falls back to a plain function on Streamlit versions without st.fragment.
    """

    def decorator(fn: Callable) -> Callable:
        fragment = getattr(st, "fragment", None)

        if fragment is None:
            return fn

        return fragment(run_every=run_every)(fn) if run_every else fragment(fn)

    return decorator


def render_html(markup: str) -> None:
    """Render a trusted, pre-escaped HTML string."""
    st.html(markup)


# ============================================================================
# SMALL HTML BUILDERS (all text is escaped here)
# ============================================================================

def icon_html(icon: str, tone: str = "blue") -> str:
    """Gradient icon badge. `icon` is a Bootstrap Icons name, e.g. 'activity'."""
    return f'<span class="ico {escape(tone)}"><i class="bi bi-{escape(icon)}"></i></span>'


def delta_pill(value: float | None, fmt: str = "{:.2f}", suffix: str = "") -> str:
    """Green up / red down change pill. Returns '' when value is None."""
    if value is None:
        return ""

    cls = "neg" if value < 0 else "pos"
    arrow = "▼" if value < 0 else "▲"

    return f'<span class="chg {cls}">{arrow} {escape(fmt.format(abs(value)))}{escape(suffix)}</span>'


def tag_pill(text: str, kind: str = "tag") -> str:
    """Small pill. kind: 'tag' (violet), 'when' (amber), 'pmuted' (neutral)."""
    if not text:
        return ""

    return f'<span class="{escape(kind)}">{escape(text)}</span>'


def status_pill(text: str, state: str = "closed") -> str:
    """Status pill for the hero banner. state: 'open', 'pre' or 'closed'."""
    return (
        f'<span class="hm-status {escape(state)}">'
        f'<span class="hm-dot"></span>{escape(text)}</span>'
    )

_COMPACT_CSS = (
    "<style>"
    ".stApp .hm-hero{min-height:0!important;padding:.65rem 1rem!important}"
    ".stApp .hm-title{font-size:1.2rem!important;line-height:1.25!important;margin:0!important;padding:0!important}"
    ".stApp .hm-eyebrow,.stApp .hm-sub,.stApp .hm-status{font-size:.8rem!important;margin:0!important}"
    ".stApp .hm-clock{font-size:1.25rem!important;line-height:1.2!important}"
    ".stApp .kpi-grid{gap:.6rem!important;margin:0!important}"
    ".stApp .kpi{min-height:0!important;padding:.55rem .8rem!important}"
    ".stApp .kpi-top{margin:0!important}"
    ".stApp .kpi-lbl{font-size:.8rem!important}"
    ".stApp .kpi .ico{width:1.7rem!important;height:1.7rem!important;flex-basis:1.7rem!important;font-size:.85rem!important}"
    ".stApp .kpi-val{font-size:1.25rem!important;line-height:1.3!important;margin:.1rem 0!important}"
    ".stApp .kpi-val.sm{font-size:1rem!important}"
    ".stApp .kpi-foot{margin:0!important}"
    ".stApp .kpi-foot span{font-size:.75rem!important;padding:.1rem .45rem!important}"
    ".stApp .kpi-wm{font-size:2.8rem!important}"
    "</style>"
)
_KPI_CSS = """<style>
.stApp .kpi-grid{display:grid!important;grid-template-columns:repeat(4,minmax(0,1fr))!important;gap:.75rem!important;margin:0!important}
.stApp .kpi{--edge:var(--accent,#4F46E5);position:relative;overflow:hidden;display:flex!important;flex-direction:column;gap:.35rem;
  min-height:0!important;height:auto!important;padding:.7rem .9rem!important;background:var(--mi-surface,#fff)!important;
  border:1px solid var(--mi-border,#E2E8F0)!important;border-left:3px solid var(--edge)!important;border-radius:12px!important;
  box-shadow:0 2px 8px rgba(15,23,42,.06)!important}
.stApp .kpi.up{--edge:var(--mi-up,#16A34A)}
.stApp .kpi.down{--edge:var(--mi-down,#DC2626)}
.stApp .kpi-top{display:flex!important;justify-content:space-between;align-items:center;gap:.5rem;margin:0!important}
.stApp .kpi-lbl{font-size:.8rem!important;font-weight:600;color:var(--mi-text-secondary,#475569);text-transform:none!important;letter-spacing:0!important}
.stApp .kpi .ico{display:grid!important;place-items:center;flex:0 0 1.6rem!important;width:1.6rem!important;height:1.6rem!important;font-size:.8rem!important;border-radius:8px!important}
.stApp .kpi-val,.stApp .kpi-val.sm{font-size:1.3rem!important;font-weight:750;line-height:1.35!important;margin:0!important;color:var(--mi-text,#0F172A);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.stApp .kpi-val.sm{font-size:1rem!important}
.stApp .kpi-foot{display:flex!important;flex-wrap:wrap;gap:.3rem;margin:0!important}
.stApp .kpi-foot span{font-size:.72rem!important;padding:.1rem .45rem!important;border-radius:999px}
.stApp .kpi-wm{display:none!important}
@media (max-width:900px){.stApp .kpi-grid{grid-template-columns:repeat(2,minmax(0,1fr))!important}}
@media (max-width:560px){.stApp .kpi-grid{grid-template-columns:minmax(0,1fr)!important}}
</style>"""
def hero_banner(
    eyebrow: str,
    title: str,
    subtitle: str = "",
    right_html: str = "",
) -> str:
    """Animated accent-colored banner. `right_html` must already be safe HTML."""
    sub = f'<div class="hm-sub">{escape(subtitle)}</div>' if subtitle else ""

    return (
        _COMPACT_CSS +
        '<div class="hm-hero">'
        '<div class="hm-hero-left">'
        f'<div class="hm-eyebrow">{escape(eyebrow)}</div>'
        f'<div class="hm-title">{escape(title)}</div>'
        f'{sub}'
        '</div>'
        f'<div class="hm-hero-right">{right_html}</div>'
        '</div>'
    )


def kpi_card(
    label: str,
    value: str,
    icon: str,
    tone: str = "blue",
    direction: str = "flat",
    foot_html: str = "",
    small: bool = False,
) -> str:
    """
    Metric card with an icon badge and a direction-colored edge.

    direction: 'up' (green), 'down' (red) or 'flat' (section accent).
    foot_html: pre-built pills (delta_pill, tag_pill, ...).
    small:     use a smaller value font for long text such as names.
    """
    val_cls = "kpi-val sm" if small else "kpi-val"
    foot = f'<div class="kpi-foot">{foot_html}</div>' if foot_html else ""

    return (
        f'<div class="kpi {escape(direction)}">'
        f'<i class="bi bi-{escape(icon)} kpi-wm"></i>'
        f'<div class="kpi-top"><span class="kpi-lbl">{escape(label)}</span>{icon_html(icon, tone)}</div>'
        f'<div class="{val_cls}">{escape(value)}</div>'
        f'{foot}'
        '</div>'
    )

def kpi_grid(cards: Iterable[str]) -> str:
    st.html(_KPI_CSS)   # styles go in separately, not through st.markdown
    return f'<div class="kpi-grid">{"".join(cards)}</div>'


def panel_header(title: str, icon: str, meta: str = "", live: bool = False) -> str:
    """Card heading with gradient icon, optional LIVE badge and right-aligned meta text."""
    live_html = '<span class="hm-live">LIVE</span>' if live else ""
    meta_html = f"<span>{escape(meta)}</span>" if meta else ""

    return (
        '<div class="hm-head">'
        f'<h2><i class="bi bi-{escape(icon)}"></i>{escape(title)}</h2>'
        f'<span class="hm-head-meta">{live_html}{meta_html}</span>'
        '</div>'
    )
# ============================================================================
# END OF UI HELPERS
# ============================================================================
