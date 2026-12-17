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
                    border: 1px solid {COLOR_MAP["gray-30"]};
                    border-radius: 16px;
                    background: {COLOR_MAP["gray-0"]};
                    color: {COLOR_MAP["gray-90"]};
                    box-shadow: 0 20px 50px rgba(15, 23, 42, 0.22);
                    pointer-events: none;
                }}
                .market-operation-spinner {{
                    width: 28px;
                    height: 28px;
                    flex: 0 0 28px;
                    border: 3px solid {COLOR_MAP["blue-100"]};
                    border-top-color: {COLOR_MAP["blue-600"]};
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
                    color: #334155;
                    font-size: 14px;
                    font-weight: 600;
                }}
                .market-operation-hint {{
                    color: #64748b;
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

# ============================================================================
# END OF UI HELPERS
# ============================================================================
