# operations/ops_admin/nse_ops.py

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date, datetime
from typing import Callable, Optional

import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from config.logger import log, clear_log
from core.styles import resolve_css_style_tokens
from core.ui_helpers import action_button

ProgressCallback = Callable[[str, int, int], None]

# {operation_key: {"ok": bool, "message": str, "finished_at": datetime, "seconds": float}}
st.session_state.setdefault("nse_runs", {})
st.session_state.setdefault("nse_summary", None)
st.session_state.setdefault("nse_progress", None)

# This page intentionally uses mostly native Streamlit elements. The styles
# below are scoped to its keyed containers for a distinctive, compact hero and
# workflow selector without overriding app-wide controls.
STYLE = resolve_css_style_tokens("""
<style>
.st-key-nse_hero {
    position: relative;
    overflow: hidden;
    padding: 1.35rem 1.5rem;
    margin-bottom: 1rem;
    font-family: ${font_family};
    background:
        radial-gradient(circle at 88% 12%, color-mix(in srgb, ${teal_50} 17%, transparent) 0, transparent 32%),
        linear-gradient(120deg, color-mix(in srgb, var(--mi-accent, ${blue_60}) 8%, var(--mi-surface, ${gray_0})) 0%, var(--mi-surface, ${gray_0}) 58%, color-mix(in srgb, ${teal_50} 8%, var(--mi-surface, ${gray_0})) 100%);
    border: 1px solid var(--mi-border, ${gray_15});
    border-radius: 18px;
    box-shadow: ${shadow_large_card};
}
.st-key-nse_hero::before {
    content: "";
    position: absolute;
    inset: 0 auto 0 0;
    width: 5px;
    background: linear-gradient(180deg, ${blue_60}, ${teal_50}, ${violet_70});
}
.nse-eyebrow {
    margin-bottom: .35rem;
    color: var(--mi-accent-dark, ${blue_80});
    font-size: ${font_xsmall};
    font-weight: ${weight_bold};
    letter-spacing: .11em;
    text-transform: uppercase;
}
.nse-hero-title {
    margin: 0;
    color: var(--mi-text, ${gray_90});
    font-size: ${font_display};
    font-weight: ${weight_extrabold};
    letter-spacing: -.025em;
    line-height: 1.15;
}
.nse-hero-copy {
    max-width: 47rem;
    margin-top: .45rem;
    color: var(--mi-text-secondary, ${neutral});
    font-size: ${font_body_small};
    line-height: 1.55;
}
.st-key-nse_workflow_switcher {
    display: inline-block;
    padding: .5rem .65rem .15rem;
    margin: .2rem 0 1rem;
    background: color-mix(in srgb, var(--mi-surface, ${gray_0}) 88%, var(--mi-accent-soft, ${blue_100}));
    border: 1px solid var(--mi-border, ${gray_15});
    border-radius: 14px;
}
.nse-switcher-label {
    margin-bottom: .35rem;
    color: var(--mi-text-secondary, ${neutral});
    font-size: ${font_xsmall};
    font-weight: ${weight_bold};
    letter-spacing: .08em;
    text-transform: uppercase;
}
@media (prefers-reduced-motion: reduce) {
    .st-key-nse_hero { transition: none; }
}
</style>
""")


# ---------------------------------------------------------------------------
# Runners (lazy imports keep the page fast to load)
# ---------------------------------------------------------------------------

def _sync_constituents(_=None) -> None:
    from services.nse.nse_data_service import upsert_nifty_index_constituents
    upsert_nifty_index_constituents()


def _load_history(_=None) -> None:
    from services.nse.nse_data_service import upsert_nse_index_history
    upsert_nse_index_history()


def _update_incremental(_=None) -> None:
    from services.nse.nse_data_service import upsert_nse_index_incremental
    upsert_nse_index_incremental()


def _update_weekly_monthly(progress: Optional[ProgressCallback] = None) -> None:
    from services.nse.nse_data_service import update_weekly_monthly_for_all_symbols
    update_weekly_monthly_for_all_symbols(
        asset_type="nse_india_index", progress_callback=progress
    )


def _refresh_indicators(progress: Optional[ProgressCallback] = None) -> None:
    from services.indicator.indicator_engine import refresh_indicators
    refresh_indicators(asset_types=["nse_india_index"], progress_callback=progress)


def _update_srt(_=None) -> None:
    from services.nse.nse_data_service import update_nse_index_srt
    update_nse_index_srt()


def _update_vix(_=None) -> None:
    from services.nse.nse_vix_service import update_vix_daily_data
    update_vix_daily_data()


def _compute_vix_features(_=None) -> None:
    from services.nse.nse_vix_service import compute_vix_features_talib
    compute_vix_features_talib()


@dataclass(frozen=True)
class Operation:
    key: str
    title: str
    description: str
    button: str
    run: Callable
    log_message: str
    progress_label: Optional[str] = None


# Order matters: later steps depend on earlier ones.
DAILY = [
    Operation("incremental", "Index prices",
              "Fetch the latest daily prices and append them.",
              "Update prices", _update_incremental, "Updating incremental data"),
    Operation("weekly_monthly", "Weekly & monthly bars",
              "Aggregate daily prices into weekly and monthly bars.",
              "Update bars", _update_weekly_monthly, "Updating weekly/monthly data",
              progress_label="Weekly/monthly"),
    Operation("indicators", "Indicators",
              "Recalculate technical indicators for every index.",
              "Update indicators", _refresh_indicators, "Refreshing indicators",
              progress_label="Indicators"),
    Operation("srt", "Daily SRT",
              "Recompute the daily SRT values.",
              "Update SRT", _update_srt, "Updating daily SRT for index"),
    Operation("vix_prices", "VIX prices",
              "Fetch the latest India VIX daily prices.",
              "Update VIX", _update_vix, "Starting VIX daily update"),
    Operation("vix_features", "VIX features",
              "Calculate VIX features with TA-Lib.",
              "Update features", _compute_vix_features, "Starting VIX feature computation (TA-Lib)"),
]

ONE_TIME = [
    Operation("constituents", "Index constituents",
              "Load the current constituents of each NIFTY index. Run when composition changes.",
              "Sync indices", _sync_constituents, "Updating index constituents"),
    Operation("history", "Historical prices",
              "Backfill full price history for all indices. Run on setup or after a reset.",
              "Load history", _load_history, "Loading historical data"),
]


# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------

def _execute(op: Operation, area: DeltaGenerator) -> bool:
    """Run one operation inside `area`, record the result, return success."""
    started = time.perf_counter()
    slot = area.empty()
    bar: Optional[DeltaGenerator] = None
    try:
        clear_log()
        log(op.log_message)

        callback: Optional[ProgressCallback] = None
        if op.progress_label:
            progress_bar = slot.progress(0.0, text=f"{op.title}: preparing...")
            bar = progress_bar
            st.session_state.nse_progress = (0.0, f"{op.title}: preparing...")

            def update_progress(timeframe: str, completed: int, total: int) -> None:
                fraction = completed / total if total else 1.0
                fraction = min(max(fraction, 0.0), 1.0)
                text = f"{op.title} · {timeframe}: {completed} of {total}"
                st.session_state.nse_progress = (fraction, text)
                progress_bar.progress(
                    fraction,
                    text=text,
                )
            callback = update_progress
        else:
            slot.caption(f"{op.title}: running...")

        op.run(callback)
        if bar is not None:
            text = f"{op.title}: complete"
            st.session_state.nse_progress = (1.0, text)
            bar.progress(1.0, text=text)
        ok, message = True, ""
    except Exception as exc:
        log(f"ERROR: {exc}", level="error")
        ok, message = False, str(exc)
        if bar is not None:
            progress, _ = st.session_state.nse_progress or (0.0, "")
            text = f"{op.title}: failed"
            st.session_state.nse_progress = (progress, text)
            bar.progress(progress, text=text)

    st.session_state.nse_runs[op.key] = {
        "ok": ok,
        "message": message,
        "finished_at": datetime.now(),
        "seconds": time.perf_counter() - started,
    }
    return ok


def _run_sequence(ops: list[Operation], area: DeltaGenerator) -> None:
    """Run steps in order and stop at the first failure."""
    with area.status("Running daily update", expanded=True) as status:
        failed: Optional[Operation] = None
        for index, op in enumerate(ops, start=1):
            status.update(label=f"Step {index} of {len(ops)}: {op.title}")
            if not _execute(op, status):
                failed = op
                break

        if failed:
            error = st.session_state.nse_runs[failed.key]["message"]
            status.update(label=f"Stopped at {failed.title}", state="error")
            st.session_state.nse_summary = (
                "error", f"Daily update stopped at {failed.title}: {error}"
            )
        else:
            status.update(label="Daily update complete", state="complete", expanded=False)
            st.session_state.nse_summary = (
                "success", f"All {len(ops)} daily steps completed."
            )


def _run_single_operation(op: Operation, area: DeltaGenerator) -> bool:
    st.session_state.nse_summary = None
    st.session_state.nse_progress = None
    ok = _execute(op, area)
    if ok:
        st.session_state.nse_summary = ("success", f"{op.title} updated.")
    else:
        error = st.session_state.nse_runs[op.key]["message"]
        st.session_state.nse_summary = ("error", f"{op.title} failed: {error}")
    return ok


def _run_all_daily_operations(area: DeltaGenerator) -> bool:
    st.session_state.nse_summary = None
    st.session_state.nse_progress = None
    _run_sequence(list(DAILY), area)
    return True


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def _state_of(op: Operation) -> str:
    run = st.session_state.nse_runs.get(op.key)
    if not run:
        return "idle"
    if not run["ok"]:
        return "failed"
    return "done" if run["finished_at"].date() == date.today() else "idle"


def _status_text(op: Operation) -> str:
    run = st.session_state.nse_runs.get(op.key)
    state = _state_of(op)
    if state == "idle" and not run:
        return "Not run this session"
    if state == "idle":
        return f"Last run {run['finished_at']:%d %b, %H:%M}"
    label = "Updated" if state == "done" else "Failed"
    return f"{label} {run['finished_at']:%H:%M} · {run['seconds']:.1f}s"


def _status_badge(state: str) -> tuple[str, str, str]:
    """Return the native badge copy, icon, and color for an operation state."""
    return {
        "done": ("Updated", ":material/check_circle:", "green"),
        "failed": ("Needs attention", ":material/error:", "red"),
        "idle": ("Ready", ":material/schedule:", "gray"),
    }[state]


def _render_row(op: Operation, area: DeltaGenerator, step: Optional[int] = None) -> None:
    """Draw one operation row and run it behind the transparent blocker."""
    state = _state_of(op)
    badge_label, badge_icon, badge_color = _status_badge(state)

    # The state remains in the key so test tooling and future diagnostics can
    # distinguish each operation's current presentation.
    with st.container(border=True, key=f"nse_operation_{state}_{op.key}"):
        details_col, status_col, action_col = st.columns(
            [4.2, 1.55, 1.35],
            vertical_alignment="bottom",
        )

        with details_col:
            if step is not None:
                st.caption(f"Step {step} · runs in dependency order")
            st.markdown(f"**{op.title}**")
            st.caption(op.description)

        with status_col:
            st.badge(badge_label, icon=badge_icon, color=badge_color)
            st.caption(_status_text(op))

        with action_col:
            result = action_button(
                op.button,
                lambda: _run_single_operation(op, area),
                clear_logs_before=False,
                transparent_overlay=True,
                width="stretch",
                icon=":material/play_arrow:",
            )
        if result is not None:
            st.rerun()

        run = st.session_state.nse_runs.get(op.key)
        if run and not run["ok"]:
            with st.expander("Error details", icon=":material/error:"):
                st.code(run["message"], language=None)


def _render_summary_metrics() -> None:
    done = sum(_state_of(op) == "done" for op in DAILY)
    failed = sum(_state_of(op) == "failed" for op in DAILY)
    times = [
        r["finished_at"]
        for op in DAILY
        if (r := st.session_state.nse_runs.get(op.key))
    ]
    last = max(times) if times else None

    last_text = f"{last:%H:%M}" if last else "None yet"

    workflow_col, exceptions_col, activity_col = st.columns(3)

    with workflow_col.container(border=True, height="stretch"):
        st.badge("Today", icon=":material/calendar_today:", color="blue")
        st.metric("Daily workflow", f"{done} / {len(DAILY)}")
        st.caption("Steps completed in this session today.")

    with exceptions_col.container(border=True, height="stretch"):
        exception_color = "red" if failed else "green"
        exception_label = "Review required" if failed else "No failures"
        exception_icon = ":material/error:" if failed else ":material/check_circle:"
        st.badge(exception_label, icon=exception_icon, color=exception_color)
        st.metric("Exceptions", failed)
        st.caption("Only failed steps need operator attention.")

    with activity_col.container(border=True, height="stretch"):
        st.badge("Session activity", icon=":material/history:", color="violet")
        st.metric("Last activity", last_text)
        st.caption("Most recent operation in this browser session.")


def handle_nse_operations() -> None:
    st.html(STYLE)

    with st.container(key="nse_hero", border=True):
        hero_col, context_col = st.columns([4.8, 1.2], vertical_alignment="center")

        with hero_col:
            st.html(
                """
                <div class="nse-eyebrow">Admin workspace · index data pipeline</div>
                <div class="nse-hero-title">NSE index operations</div>
                <div class="nse-hero-copy">Coordinate daily price updates, derived analytics, and one-time index setup from a single operational workspace.</div>
                """
            )

        with context_col:
            st.badge(
                "NSE indices",
                icon=":material/account_balance:",
                color="blue",
            )
            st.badge(
                "Dependency aware",
                icon=":material/account_tree:",
                color="violet",
            )

    _render_summary_metrics()

    summary = st.session_state.nse_summary
    if summary:
        if summary[0] == "success":
            st.success(summary[1], icon=":material/check_circle:")
        else:
            st.error(summary[1], icon=":material/error:")

    # Progress for any run appears here, above the lists.
    run_area = st.container()

    with st.container(key="nse_workflow_switcher"):
        st.html("<div class='nse-switcher-label'>Choose a workflow</div>")
        workflow = st.segmented_control(
            "NSE workflow",
            options=["Daily update", "One-time setup"],
            default="Daily update",
            key="nse_workflow",
            label_visibility="collapsed",
        ) or "Daily update"

    if workflow == "Daily update":
        head_col, action_col = st.columns([4.5, 1.5], vertical_alignment="bottom")
        with head_col:
            st.subheader("Daily update")
            st.caption(
                "Run all steps in dependency order, or run an individual step when needed."
            )
        with action_col:
            result = action_button(
                "Run all steps",
                lambda: _run_all_daily_operations(run_area),
                clear_logs_before=False,
                transparent_overlay=True,
                width="stretch",
                icon=":material/play_circle:",
            )
        if result is not None:
            st.rerun()

        for number, op in enumerate(DAILY, start=1):
            _render_row(op, run_area, step=number)

    else:
        st.subheader("One-time setup")
        st.caption("Setup and backfill tasks. These are rarely needed.")
        for op in ONE_TIME:
            _render_row(op, run_area)

    if st.session_state.nse_progress:
        progress, text = st.session_state.nse_progress
        run_area.progress(progress, text=text)
