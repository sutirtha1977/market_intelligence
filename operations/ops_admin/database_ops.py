# operations/ops_admin/database_ops.py
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Callable

import streamlit as st

from config.logger import clear_log, log
from core.ui_helpers import action_button
from core.styles import resolve_css_style_tokens


@dataclass(frozen=True)
class Operation:
    key: str
    title: str
    description: str
    button_label: str
    log_message: str
    run: Callable[[], Any]
    success_message: str | Callable[[Any], str]


def _create_equity_database() -> None:
    from database.create_equity_database import create_equity_database

    create_equity_database(
        drop_existing=bool(st.session_state.get("db_drop_existing", False))
    )


def _refresh_symbols() -> None:
    from services.symbol.symbol_service import refresh_symbols

    refresh_symbols()


def _refresh_yahoo_symbol_info() -> None:
    from services.symbol.symbol_service import refresh_yahoo_symbol_info

    refresh_yahoo_symbol_info()


def _refresh_india_equity_futures() -> int:
    from services.nse.nse_future_service import refresh_india_equity_futures

    return refresh_india_equity_futures()


def _update_nse_holidays() -> None:
    from services.common.utility_service import upsert_nse_holidays

    upsert_nse_holidays()


SETUP_OPERATIONS = [
    Operation(
        key="create_database",
        title="Create equity database",
        description="Create the equity tables and initialize the database schema.",
        button_label="Create Equity Database",
        log_message="Creating Equity database",
        run=_create_equity_database,
        success_message="Equity database created successfully.",
    )
]

REFERENCE_DATA_OPERATIONS = [
    Operation(
        key="refresh_symbols",
        title="Refresh symbols",
        description="Refresh the supported equity symbol list.",
        button_label="Refresh Symbols",
        log_message="Refreshing symbols",
        run=_refresh_symbols,
        success_message="Symbols refreshed successfully.",
    ),
    Operation(
        key="refresh_yahoo_symbol_info",
        title="Update Yahoo symbol information",
        description="Refresh company and instrument information for Yahoo symbols.",
        button_label="Update Symbols Info",
        log_message="Updating Yahoo symbol information",
        run=_refresh_yahoo_symbol_info,
        success_message="Yahoo symbol information updated successfully.",
    ),
    Operation(
        key="refresh_india_equity_futures",
        title="Refresh India equity futures",
        description="Refresh the available India equity futures instruments.",
        button_label="Refresh Futures",
        log_message="Refreshing India equity futures",
        run=_refresh_india_equity_futures,
        success_message=lambda updated: (
            f"India equity futures refreshed successfully. "
            f"{updated} symbols updated."
        ),
    ),
    Operation(
        key="update_nse_holidays",
        title="Update NSE holiday calendar",
        description="Update the stored NSE trading holiday calendar.",
        button_label="Update Exchange Calendar",
        log_message="Updating NSE holiday calendar",
        run=_update_nse_holidays,
        success_message="NSE holiday calendar updated successfully.",
    ),
]

ALL_OPERATIONS = SETUP_OPERATIONS + REFERENCE_DATA_OPERATIONS

STYLE = resolve_css_style_tokens("""
<style>
.st-key-database_hero {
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
.st-key-database_hero::before {
    content: "";
    position: absolute;
    inset: 0 auto 0 0;
    width: 5px;
    background: linear-gradient(180deg, ${blue_60}, ${teal_50}, ${violet_70});
}
.database-eyebrow {
    margin-bottom: .35rem;
    color: var(--mi-accent-dark, ${blue_80});
    font-size: ${font_xsmall};
    font-weight: ${weight_bold};
    letter-spacing: .11em;
    text-transform: uppercase;
}
.database-title {
    margin: 0;
    color: var(--mi-text, ${gray_90});
    font-size: ${font_display};
    font-weight: ${weight_extrabold};
    letter-spacing: -.025em;
    line-height: 1.15;
}
.database-subtitle {
    max-width: 47rem;
    margin-top: .45rem;
    color: var(--mi-text-secondary, ${neutral});
    font-size: ${font_body_small};
    line-height: 1.55;
}
</style>
""")


def _initialize_state() -> None:
    st.session_state.setdefault("database_runs", {})
    st.session_state.setdefault("database_summary", None)
    st.session_state.setdefault("db_drop_existing", False)


def _state_of(operation: Operation) -> str:
    record = st.session_state.database_runs.get(operation.key)
    if not record:
        return "idle"
    if record.get("status") == "failed":
        return "failed"
    finished_at = record.get("finished_at")
    if isinstance(finished_at, datetime) and finished_at.date() == date.today():
        return "done"
    return "idle"


def _execute_operation(operation: Operation) -> bool:
    started_at = time.perf_counter()
    try:
        clear_log()
        log(operation.log_message)
        if operation.key == "create_database":
            log(
                "Drop existing tables: "
                f"{bool(st.session_state.get('db_drop_existing', False))}"
            )

        result = operation.run()
        message = (
            operation.success_message(result)
            if callable(operation.success_message)
            else operation.success_message
        )
        log(message)
        st.session_state.database_runs[operation.key] = {
            "status": "done",
            "finished_at": datetime.now(),
            "duration": time.perf_counter() - started_at,
            "message": message,
        }
        return True
    except Exception as exc:
        message = f"ERROR: {operation.title} failed: {exc}"
        log(message, level="error")
        st.session_state.database_runs[operation.key] = {
            "status": "failed",
            "finished_at": datetime.now(),
            "duration": time.perf_counter() - started_at,
            "message": str(exc),
        }
        return False


def _run_operation(operation: Operation) -> bool:
    succeeded = _execute_operation(operation)
    record = st.session_state.database_runs[operation.key]
    st.session_state.database_summary = (
        "success" if succeeded else "error",
        record["message"],
    )
    return succeeded


def _render_summary() -> None:
    summary = st.session_state.database_summary
    if summary:
        level, message = summary
        if level == "success":
            st.success(message, icon=":material/check_circle:")
        else:
            st.error(message, icon=":material/error:")

    records = st.session_state.database_runs
    completed_today = sum(
        1
        for operation in ALL_OPERATIONS
        if _state_of(operation) == "done"
    )
    failed = sum(
        _state_of(operation) == "failed" for operation in ALL_OPERATIONS
    )
    timestamps = [
        record["finished_at"]
        for record in records.values()
        if isinstance(record.get("finished_at"), datetime)
    ]
    last_activity = f"{max(timestamps):%d %b, %H:%M}" if timestamps else "—"

    first, second, third = st.columns(3)
    first.metric("Operations completed today", completed_today)
    second.metric("Failed operations", failed)
    third.metric("Last activity", last_activity)


def _render_operation(operation: Operation) -> None:
    state = _state_of(operation)
    record = st.session_state.database_runs.get(operation.key, {})
    badge = {"idle": "Pending", "done": "Completed", "failed": "Failed"}[state]

    with st.container(border=True, key=f"database_operation_{operation.key}_{state}"):
        details, status, action = st.columns([4.3, 1.3, 1.6], vertical_alignment="center")

        with details:
            st.markdown(f"#### {operation.title}")
            st.caption(operation.description)
            if operation.key == "create_database":
                drop_existing = st.checkbox(
                    "Drop existing tables",
                    key="db_drop_existing",
                    help="This permanently removes the existing equity tables before setup.",
                )
                if drop_existing:
                    st.warning(
                        "Existing equity tables will be dropped before the database is created.",
                        icon=":material/warning:",
                    )

        with status:
            st.badge(
                badge,
                icon=(
                    ":material/check_circle:"
                    if state == "done"
                    else ":material/error:"
                    if state == "failed"
                    else ":material/pending:"
                ),
                color="green" if state == "done" else "red" if state == "failed" else "gray",
            )
            if record.get("duration") is not None:
                finished_at = record.get("finished_at")
                run_time = (
                    f"{finished_at:%H:%M} · "
                    if isinstance(finished_at, datetime)
                    else ""
                )
                st.caption(f"{run_time}{record['duration']:.1f}s")

        with action:
            result = action_button(
                operation.button_label,
                lambda: _run_operation(operation),
                clear_logs_before=False,
                transparent_overlay=True,
                width="stretch",
                icon=":material/play_arrow:",
            )
            if result is not None:
                st.rerun()

        if state == "failed":
            with st.expander("Show operation error"):
                st.error(record.get("message", "The operation failed."))


def handle_database_operations() -> None:
    _initialize_state()
    st.html(STYLE)

    with st.container(key="database_hero", border=True):
        hero, label = st.columns([4.5, 1.2], vertical_alignment="center")
        with hero:
            st.html(
                """
                <div class="database-eyebrow">Admin control center</div>
                <h1 class="database-title">Database operations</h1>
                <p class="database-subtitle">
                    Initialize the equity schema and maintain reference data.
                </p>
                """
            )
        with label:
            st.badge("EQUITY DATA", icon=":material/database:", color="blue")

    _render_summary()

    workflow = st.segmented_control(
        "Database workflow",
        options=["Setup", "Reference data"],
        default="Setup",
        key="database_workflow",
        label_visibility="collapsed",
    )
    if workflow == "Reference data":
        st.subheader("Reference data")
        st.caption("These maintenance operations can be run independently.")
        operations = REFERENCE_DATA_OPERATIONS
    else:
        st.subheader("Database setup")
        st.caption("Create or recreate the database schema. Existing tables are preserved by default.")
        operations = SETUP_OPERATIONS

    for operation in operations:
        _render_operation(operation)
