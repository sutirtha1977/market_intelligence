"""Run-and-review page shared by scanners and strategies."""

from datetime import datetime

import pandas as pd
import streamlit as st

from config.db_config import ASSET_CHOICE_MAP
from core.components import (
    Stat,
    empty_state,
    run_button,
    section_title,
    stat_strip,
)
from operations.common.queries import clear_market_caches, to_csv
from operations.common.scan_workstation import (
    open_chart,
    render_workstation,
    reset_view,
    state_key,
    year_filter,
)
from services.scanners.registry import ScanDefinition

_NUMBER = st.column_config.NumberColumn
_COLUMNS = {
    "ID": None,
    "Symbol": st.column_config.TextColumn(pinned=True, width=112),
    "Signal Date": st.column_config.DateColumn("Date", format="DD MMM YYYY", width=104),
    "Signal Timeframe": st.column_config.TextColumn("Bar", width="small"),
    "Market Cap (Cr)": _NUMBER("Market cap (₹ Cr)", format="localized"),
    "Open": _NUMBER(format="localized", width="small"),
    "High": _NUMBER(format="localized", width="small"),
    "Low": _NUMBER(format="localized", width="small"),
    "Close": _NUMBER(format="localized", width="small"),
}
_ORDER = ("Symbol", "Signal Date", "Close", "Sector", "Market Cap (Cr)",
          "Signal Timeframe", "Open", "High", "Low")


def render_scan(scan: ScanDefinition, *, default_lookback: int = 1) -> None:
    """Run settings and results, or the chart workstation once a signal is opened."""
    result = st.session_state.get(state_key(scan))
    if st.session_state.get(f"{scan.name}_chart") and result and not result["signals"].empty:
        render_workstation(scan, result)
        return

    # Widgets that are not drawn lose their value, so keep the run settings here.
    st.session_state.setdefault(f"{scan.name}_year", datetime.now().year)
    st.session_state.setdefault(f"{scan.name}_lookback", default_lookback)
    for name in ("asset", "year", "lookback"):
        key = f"{scan.name}_{name}"
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]

    with st.container(key="panel_scan"):
        section_title(scan.title, scan.description)
        blocked = scan.unavailable_reason
        if blocked:
            st.warning(f"{scan.title} can't run. {blocked}", icon=":material/block:")

        asset_col, year_col, lookback_col, run_col = st.columns(
            [1.6, 1, 1, 1.1], gap="medium", vertical_alignment="bottom"
        )
        markets = list(ASSET_CHOICE_MAP)[:1] if scan.india_only else list(ASSET_CHOICE_MAP)
        asset_key = ASSET_CHOICE_MAP[asset_col.selectbox(
            "Market", markets, key=f"{scan.name}_asset", disabled=bool(blocked),
        )]
        this_year = datetime.now().year
        start_year = year_col.number_input(
            "Latest year", 2000, this_year, key=f"{scan.name}_year",
            help="The scan starts here and works backwards.", disabled=bool(blocked),
        )
        lookback = lookback_col.number_input(
            "Years to scan", 1, 20, key=f"{scan.name}_lookback",
            disabled=bool(blocked),
        )

        def task() -> None:
            signals = scan.run(
                asset_type=asset_key, start_year=int(start_year), lookback_years=int(lookback)
            )
            clear_market_caches()
            reset_view(scan)
            st.session_state[state_key(scan)] = {
                "signals": signals,
                "asset_key": asset_key,
                "ran_at": datetime.now(),
            }

        with run_col:
            run_button("Run scan", task, key=f"{scan.name}_run", disabled=bool(blocked))

        with st.expander(f"Rules ({len(scan.rules)})", icon=":material/rule:", expanded=bool(blocked)):
            st.caption("A signal needs every rule to be true.")
            st.markdown("\n".join(f"- {rule}" for rule in scan.rules))

    if not blocked:
        _render_results(scan)


def _render_results(scan: ScanDefinition) -> None:
    result = st.session_state.get(state_key(scan))
    if result is None:
        empty_state(
            "No scan run yet in this session",
            "Choose the market and years above, then select Run scan. "
            "Earlier signals are on the Scanner signals page.",
            "radar",
        )
        return
    signals: pd.DataFrame = result["signals"]
    failed = signals.attrs.get("failed_years")
    if failed:
        st.warning(
            f"These years failed and are missing below: {', '.join(map(str, failed))}. "
            "Details are in logs/app.log.",
            icon=":material/warning:",
        )
    if signals.empty:
        empty_state("No signals found", "Scan more years, or choose another market.")
        return

    signals = signals.reset_index(drop=True)
    shown = year_filter(scan, signals, "results")
    signals_shown = signals.iloc[shown].reset_index(drop=True)

    dates = signals_shown["Signal Date"]
    stat_strip([
        Stat("Signals", f"{len(signals_shown):,}", f"{scan.side.lower()} side"),
        Stat("Unique symbols", f"{signals_shown['Symbol'].nunique():,}"),
        Stat("Newest", f"{dates.max():%d %b %Y}", f"{int((dates == dates.max()).sum())} on that date"),
        Stat("Oldest", f"{dates.min():%d %b %Y}", f"Scan finished {result['ran_at']:%d %b, %H:%M}"),
    ])

    with st.container(key="panel_scan_signals"):
        section_title("Signals", "Select a row to open its chart")
        opened = st.session_state.get(f"{scan.name}_opened", 0)
        selection = st.dataframe(
            signals_shown,
            hide_index=True,
            height=520,
            column_order=_ORDER,
            column_config=_COLUMNS,
            on_select="rerun",
            selection_mode="single-row",
            # A new key after each visit to the chart, so the old selection cannot reopen it.
            key=f"{scan.name}_table_{result['ran_at']:%H%M%S}_{len(signals_shown)}_{opened}",
            alt=f"{scan.title} signals",
        )
        open_col, csv_col = st.columns(2)
        open_col.button(
            "Open charts", key=f"{scan.name}_open", type="primary", width="stretch",
            icon=":material/candlestick_chart:", on_click=open_chart, args=(scan, shown[0]),
        )
        csv_col.download_button(
            "Download CSV", lambda: to_csv(signals_shown), f"{scan.name}_signals.csv", "text/csv",
            icon=":material/download:", on_click="ignore", width="stretch",
        )
    rows = selection.selection.rows
    if rows and rows[0] < len(shown):
        open_chart(scan, shown[rows[0]])
        st.rerun()
