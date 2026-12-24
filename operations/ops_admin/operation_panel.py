"""Operation rows and run history shared by the admin workspaces."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

import streamlit as st

from config.logger import log
from core.components import Stat, run_button, stat_strip
from operations.common.queries import clear_market_caches

ProgressCallback = Callable[..., None]


@dataclass(frozen=True)
class Operation:
    """A maintenance task.

    `run` receives a progress callback and may return a count or message.
    `confirm` describes what is lost; when set, the user must tick it first.
    """

    key: str
    title: str
    description: str
    button: str
    run: Callable[[ProgressCallback], object]
    success: Callable[[object], str]
    confirm: str = ""
    icon: str = "play_arrow"


def _history() -> dict[str, dict]:
    return st.session_state.setdefault("admin_runs", {})


def make_progress(slot) -> ProgressCallback:
    """Adapt (timeframe, [phase,] done, total) callbacks to one progress bar."""

    def update(label: str, *values) -> None:
        *phase, done, total = values
        text = ", ".join([label, *phase])
        fraction = min(max(done / total, 0.0), 1.0) if total else 1.0
        slot.progress(fraction, text=f"{text}: {done:,} of {total:,}")

    return update


def execute(operation: Operation, slot) -> None:
    """Run one operation, record the outcome and re-raise failures."""
    started = time.perf_counter()
    log(f"Operation started: {operation.title}")
    record = {"ok": False, "message": ""}
    try:
        record["message"] = operation.success(operation.run(make_progress(slot)))
        record["ok"] = True
        log(record["message"])
    except Exception as exc:
        record["message"] = str(exc)
        raise
    finally:
        record |= {"at": datetime.now(), "seconds": time.perf_counter() - started}
        _history()[operation.key] = record
        # Even a failed run may have committed part of its work.
        clear_market_caches()
        slot.empty()


def render_status(operations: list[Operation]) -> None:
    """Session summary for a workspace."""
    runs = [_history()[op.key] for op in operations if op.key in _history()]
    done = sum(run["ok"] for run in runs)
    failed = len(runs) - done
    last = max((run["at"] for run in runs), default=None)
    stat_strip([
        Stat("Completed this session", f"{done} of {len(operations)}"),
        Stat("Failed", str(failed), "See the affected rows below" if failed else "",
             tone="down" if failed else ""),
        Stat("Last activity", f"{last:%H:%M}" if last else "—",
             f"{last:%d %b %Y}" if last else "Nothing has run yet"),
    ])


def _render_outcome(operation: Operation) -> None:
    run = _history().get(operation.key)
    if not run:
        st.badge("Not run this session", icon=":material/schedule:", color="gray")
        return
    if run["ok"]:
        st.badge("Done", icon=":material/check:", color="green")
    else:
        st.badge("Failed", icon=":material/error:", color="red")
    st.caption(f"{run['at']:%H:%M}, took {run['seconds']:.1f}s")


def render_operation(operation: Operation, step: int | None = None) -> None:
    """One row: what it does, its last outcome and the button to run it."""
    with st.container(key=f"panel_op_{operation.key}"):
        copy, outcome, action = st.columns([4, 1.6, 1.6], vertical_alignment="center")
        with copy:
            st.markdown(f"**{f'{step}. ' if step else ''}{operation.title}**")
            st.caption(operation.description)
            confirmed = not operation.confirm or st.checkbox(
                operation.confirm, key=f"confirm_{operation.key}"
            )
        with outcome:
            _render_outcome(operation)
        slot = st.empty()
        with action:
            finished = run_button(
                operation.button,
                lambda: execute(operation, slot),
                key=f"run_{operation.key}",
                icon_name=operation.icon,
                disabled=not confirmed,
                primary=False,
                show_error=False,  # the row shows its own outcome below
            )
        run = _history().get(operation.key)
        if finished:
            st.rerun()
        if run:
            message = st.success if run["ok"] else st.error
            message(run["message"], icon=":material/check_circle:" if run["ok"] else ":material/error:")


def render_sequence(label: str, operations: list[Operation], key: str) -> None:
    """Button that runs every step in order and stops at the first failure."""
    slot = st.empty()

    def task() -> None:
        for number, operation in enumerate(operations, start=1):
            slot.progress(
                (number - 1) / len(operations),
                text=f"Step {number} of {len(operations)}: {operation.title}",
            )
            try:
                execute(operation, st.empty())
            except Exception as exc:
                raise RuntimeError(f"Stopped at step {number}, {operation.title}: {exc}") from exc
        slot.empty()

    if run_button(label, task, key=key, icon_name="playlist_play"):
        st.toast(f"All {len(operations)} steps finished", icon=":material/check_circle:")
        st.rerun()
