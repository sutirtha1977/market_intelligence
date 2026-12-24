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

# One column layout shared by the header row and every operation row, so the
# button column has the same left edge and width everywhere.
# [icon, title + description, status, button]
ROW_COLUMNS = [0.5, 4, 2.4, 1.6]

# Modern pipeline-board styling.
#  * KPI cards on top, rows as cards with a status-coloured left edge
#  * status chips, step badges, pill tabs, gradient progress bar
#  * every button inside the tabs fills its column (one width for all)
STYLE = resolve_css_style_tokens("""
<style>
:root {
    --brand: var(--accent, var(--mi-accent, ${primary}));
    --brand-2: var(--accent-end, var(--mi-accent, ${primary}));
    --brand-soft: var(--accent-soft, var(--mi-accent-soft, ${primary_light}));
    --ink: var(--mi-text, ${text});
    --muted: var(--mi-text-secondary, ${text_secondary});
    --line: var(--mi-border, ${border});
    --ok: var(--mi-up, ${up});
    --ok-soft: var(--mi-up-bg, ${up_bg});
    --bad: var(--mi-down, ${down});
    --bad-soft: var(--mi-down-bg, ${down_bg});
}

[data-testid="stAppViewContainer"] {
    font-family: ${font_family};
}

/* ---------- KPI cards ---------- */
.kpi-row {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 14px;
    margin-bottom: 14px;
}
.kpi {
    padding: 14px 16px;
    border-radius: 14px;
    background: var(--mi-surface, ${gray_0});
    border: 1px solid var(--line);
    border-top: 4px solid var(--k, var(--brand));
    box-shadow: ${shadow_card};
}
.kpi-blue   { --k: ${blue_60}; }
.kpi-green  { --k: ${emerald_600}; }
.kpi-red    { --k: ${red_70}; }
.kpi-violet { --k: ${violet_70}; }
.kpi-label {
    font-size: ${font_xsmall}; font-weight: ${weight_semibold};
    letter-spacing: .6px; text-transform: uppercase;
    color: var(--muted);
}
.kpi-value {
    margin-top: 4px;
    font-size: ${font_display}; font-weight: ${weight_extrabold};
    color: var(--k, var(--ink));
    line-height: 1.15;
}
.kpi-bar {
    margin-top: 10px; height: 6px;
    background: var(--mi-border, ${gray_20}); border-radius: 999px; overflow: hidden;
}
.kpi-bar > span {
    display: block; height: 100%; border-radius: 999px;
    background: linear-gradient(90deg, ${blue_60}, ${violet_70});
}

/* ---------- operation rows ---------- */

[class*="st-key-row_"] {
    padding: .7rem 1rem;
    margin-bottom: .5rem;
    background: var(--mi-surface, ${gray_0});
    border: 1px solid var(--line);
    border-left: 4px solid var(--mi-border, ${gray_30});
    border-radius: 14px;
    box-shadow: ${shadow_row};
    transition: box-shadow .2s ease;
}

[class*="st-key-row_"]:hover {
    box-shadow: ${shadow_card_hover};
}

/* Status colours */
.st-key-row_done {
    border-left-color: var(--ok);
}

.st-key-row_failed {
    border-left-color: var(--bad);
    background: var(--mi-down-bg, ${negative_surface});
}

.row-title { font-size: ${font_heading_small}; font-weight: ${weight_bold}; color: var(--ink); line-height: 1.25; }
.row-desc  { font-size: ${font_compact}; color: var(--muted); margin-top: 2px; }

/* step badge */
.badge {
    width: 36px; height: 36px;
    display: flex; align-items: center; justify-content: center;
    border-radius: 50%;
    font-size: ${font_body_small}; font-weight: ${weight_extrabold};
}
.badge-idle   { background: var(--mi-surface-alt, ${gray_10}); color: var(--muted); border: 1px solid var(--line); }
.badge-done   { background: linear-gradient(135deg, ${emerald_600}, ${green_highlight}); color: ${white};
                box-shadow: ${shadow_badge_success}; }
.badge-failed { background: linear-gradient(135deg, ${red_70}, ${red_highlight}); color: ${white};
                box-shadow: ${shadow_badge_error}; }

/* status chip */
.chip {
    display: inline-block;
    padding: 4px 12px; border-radius: 999px;
    font-size: ${font_xsmall}; font-weight: ${weight_semibold}; white-space: nowrap;
}
.chip-idle   { background: var(--mi-surface-alt, ${gray_10}); color: var(--muted); }
.chip-done   { background: var(--ok-soft); color: ${success_dark}; }
.chip-failed { background: var(--bad-soft); color: ${error_dark}; }

/* ---------- tabs ---------- */
[data-testid="stTabs"] [data-baseweb="tab-list"] {
    gap: 6px;
    border-bottom: 1px solid var(--line);
}
[data-testid="stTabs"] button[role="tab"] {
    padding: .5rem 1.1rem;
    border-radius: 10px 10px 0 0;
    color: var(--muted);
}
[data-testid="stTabs"] button[role="tab"] p { font-weight: ${weight_semibold}; font-size: ${font_base}; }
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
    background: var(--brand-soft);
    color: var(--brand);
}
[data-testid="stTabs"] [data-baseweb="tab-highlight"] {
    height: 3px;
    background: linear-gradient(90deg, var(--brand), var(--brand-2));
}

/* ---------- buttons: one width, outlined rows + filled "Run all" ---------- */
[data-testid="stTabs"] .stElementContainer:has(.stButton),
[data-testid="stTabs"] .stButton {
    width: 100% !important;
}
[data-testid="stTabs"] .stButton > button {
    width: 100% !important;
    min-height: 2.8rem;
    white-space: nowrap;
    border-radius: 10px;
    background: var(--mi-surface, ${gray_0});
    border: 1px solid var(--mi-border, ${blue_20});
    color: var(--brand);
    font-weight: ${weight_semibold};
    transition: all .15s ease;
}
[data-testid="stTabs"] .stButton > button p { color: inherit; font-size: ${font_body_small}; font-weight: ${weight_semibold}; }
[data-testid="stTabs"] .stButton > button:hover {
    background: var(--brand-soft);
    border-color: var(--brand);
}
[data-testid="stTabs"] .st-key-run_all .stButton > button {
    background: linear-gradient(135deg, var(--brand), var(--brand-2));
    border: none;
    color: ${white};
    box-shadow: ${shadow_button};
}
[data-testid="stTabs"] .st-key-run_all .stButton > button:hover {
    filter: brightness(1.08);
    transform: translateY(-1px);
}

/* ---------- progress, alerts, expander ---------- */
[data-testid="stProgress"] [role="progressbar"] { border-radius: 999px; }
[data-testid="stProgress"] [role="progressbar"] > div {
    background: linear-gradient(90deg, var(--brand), var(--brand-2)) !important;
    border-radius: 999px;
}
[data-testid="stAlert"] { border-radius: 12px; font-size: ${font_base}; }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { font-size: ${font_compact}; }
[data-testid="stProgress"] p { font-size: ${font_compact}; }
[data-testid="stExpander"] { border-radius: 10px; }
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


def _badge_html(state: str, step: Optional[int]) -> str:
    glyph = {"done": "✓", "failed": "!"}.get(state, str(step) if step else "•")
    return f'<div class="badge badge-{state}">{glyph}</div>'


def _render_row(op: Operation, area: DeltaGenerator, step: Optional[int] = None) -> None:
    """Draw one operation row and run it behind the transparent blocker."""
    state = _state_of(op)

    # The state is part of the key so the card can be coloured by status.
    with st.container(key=f"row_{state}_{op.key}"):
        icon_col, text_col, status_col, action_col = st.columns(
            ROW_COLUMNS, vertical_alignment="center"
        )
        icon_col.markdown(_badge_html(state, step), unsafe_allow_html=True)
        text_col.markdown(
            f'<div class="row-title">{op.title}</div>'
            f'<div class="row-desc">{op.description}</div>',
            unsafe_allow_html=True,
        )
        status_col.markdown(
            f'<span class="chip chip-{state}">{_status_text(op)}</span>',
            unsafe_allow_html=True,
        )
        with action_col:
            result = action_button(
                op.button,
                lambda: _run_single_operation(op, area),
                clear_logs_before=False,
                transparent_overlay=True,
            )
        if result is not None:
            st.rerun()

        run = st.session_state.nse_runs.get(op.key)
        if run and not run["ok"]:
            with st.expander("Error details"):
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

    pct = int(100 * done / len(DAILY)) if DAILY else 0
    failed_tone = "red" if failed else "green"
    last_text = f"{last:%H:%M}" if last else "None yet"

    st.markdown(
        '<div class="kpi-row">'
        '<div class="kpi kpi-blue">'
        '<div class="kpi-label">Daily steps updated today</div>'
        f'<div class="kpi-value">{done} of {len(DAILY)}</div>'
        f'<div class="kpi-bar"><span style="width:{pct}%"></span></div>'
        '</div>'
        f'<div class="kpi kpi-{failed_tone}">'
        '<div class="kpi-label">Failed</div>'
        f'<div class="kpi-value">{failed}</div>'
        '</div>'
        '<div class="kpi kpi-violet">'
        '<div class="kpi-label">Last activity</div>'
        f'<div class="kpi-value">{last_text}</div>'
        '</div>'
        '</div>',
        unsafe_allow_html=True,
    )


def handle_nse_operations() -> None:
    # st.subheader("NSE index data")
    # st.caption("Update index prices, indicators and VIX data.")

    st.markdown(STYLE, unsafe_allow_html=True)

    _render_summary_metrics()

    summary = st.session_state.nse_summary
    if summary:
        (st.success if summary[0] == "success" else st.error)(summary[1])

    # Progress for any run appears here, above the lists.
    run_area = st.container()

    daily_tab, one_time_tab = st.tabs(["Daily update", "One-time setup"])

    with daily_tab:
        # Same columns as the rows below, so "Run all steps" sits directly
        # above the row buttons with the same width.
        _, head, _, action = st.columns(ROW_COLUMNS, vertical_alignment="center")
        head.caption("Steps run top to bottom. Each step needs the one before it.")
        with action:
            with st.container(key="run_all"):
                result = action_button(
                    "Run all steps",
                    lambda: _run_all_daily_operations(run_area),
                    clear_logs_before=False,
                    transparent_overlay=True,
                )
        if result is not None:
            st.rerun()

        for number, op in enumerate(DAILY, start=1):
            _render_row(op, run_area, step=number)

    with one_time_tab:
        st.caption("Setup and backfill tasks. These are rarely needed.")
        for op in ONE_TIME:
            _render_row(op, run_area)

    if st.session_state.nse_progress:
        progress, text = st.session_state.nse_progress
        run_area.progress(progress, text=text)