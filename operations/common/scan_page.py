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
    signed_tone,
    stat_strip,
)
from operations.common.price_chart import (
    BOLLINGER,
    VOLUME,
    ChartSpec,
    SignalMark,
    indicator_columns,
    render_price_chart,
    signal_bar,
)
from operations.common.queries import clear_market_caches, price_history_around, to_csv
from services.scanners.registry import ScanDefinition

CHART_OVERLAYS = ("SMA 20", "SMA 50", BOLLINGER, VOLUME)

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


def _state_key(scan: ScanDefinition) -> str:
    return f"scan_{scan.name}"


def render_scan(scan: ScanDefinition, *, default_lookback: int = 1) -> None:
    """Description, run settings, rules and the latest results."""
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
            "Latest year", 2000, this_year, this_year, key=f"{scan.name}_year",
            help="The scan starts here and works backwards.", disabled=bool(blocked),
        )
        lookback = lookback_col.number_input(
            "Years to scan", 1, 20, default_lookback, key=f"{scan.name}_lookback",
            disabled=bool(blocked),
        )

        def task() -> None:
            signals = scan.run(
                asset_type=asset_key, start_year=int(start_year), lookback_years=int(lookback)
            )
            clear_market_caches()
            st.session_state[_state_key(scan)] = {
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
    result = st.session_state.get(_state_key(scan))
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

    years = sorted(signals["Signal Date"].dt.year.unique(), reverse=True)
    if len(years) > 1:
        year = st.segmented_control(
            "Year", ["All", *years], default="All", required=True, key=f"{scan.name}_filter",
        )
        if year != "All":
            signals = signals[signals["Signal Date"].dt.year == year].reset_index(drop=True)

    dates = signals["Signal Date"]
    stat_strip([
        Stat("Signals", f"{len(signals):,}", f"{scan.side.lower()} side"),
        Stat("Unique symbols", f"{signals['Symbol'].nunique():,}"),
        Stat("Newest", f"{dates.max():%d %b %Y}", f"{int((dates == dates.max()).sum())} on that date"),
        Stat("Oldest", f"{dates.min():%d %b %Y}", f"Scan finished {result['ran_at']:%d %b, %H:%M}"),
    ])

    table_col, chart_col = st.columns([1.15, 2.6], gap="medium")
    with table_col, st.container(key="panel_scan_signals"):
        section_title("Signals", "Select a row to chart it")
        selection = st.dataframe(
            signals,
            hide_index=True,
            height=650,
            column_order=_ORDER,
            column_config=_COLUMNS,
            on_select="rerun",
            selection_mode="single-row",
            # A new run gets a new widget, so an old selection cannot point at it.
            key=f"{scan.name}_table_{result['ran_at']:%H%M%S}_{len(signals)}",
            alt=f"{scan.title} signals",
        )
        st.download_button(
            "Download CSV", lambda: to_csv(signals), f"{scan.name}_signals.csv", "text/csv",
            icon=":material/download:", on_click="ignore", width="stretch",
        )
    rows = selection.selection.rows
    with chart_col:
        if rows and rows[0] < len(signals):
            _render_signal(scan, signals.iloc[rows[0]], result["asset_key"])
        else:
            empty_state(
                "No signal selected",
                "Select a row to see its price history, levels and performance.",
                "candlestick_chart",
            )


def move_since(entry: float, latest: float, short: bool) -> float:
    """Percent move in the signal's favour."""
    if not entry:
        return 0.0
    move = (latest / entry - 1) * 100
    return -move if short else move


def _render_signal(scan: ScanDefinition, signal: pd.Series, asset_key: str) -> None:
    timeframe, short = signal["Signal Timeframe"], scan.side == "Short"
    try:
        history = price_history_around(
            asset_key, int(signal["ID"]), timeframe, signal["Signal Date"],
            indicators=indicator_columns(CHART_OVERLAYS, relative_strength=True),
        )
    except Exception as exc:
        st.error(f"Price history could not be read. {exc}")
        return
    if history.empty:
        empty_state("No price history", f"No {timeframe} bars are stored near this signal.")
        return

    entry = float(history["close"].iloc[signal_bar(history, signal["Signal Date"])])
    latest = history.iloc[-1]
    move = move_since(entry, float(latest["close"]), short)
    stat_strip([
        Stat(f"Move for the {scan.side.lower()} side", f"{move:+.2f}%",
             f"to {latest['date']:%d %b %Y}", signed_tone(move)),
        Stat("Close on signal bar", f"{entry:,.2f}", f"{signal['Signal Date']:%d %b %Y}"),
        Stat("Last close shown", f"{latest['close']:,.2f}"),
    ])
    render_price_chart(history, ChartSpec(
        title=f"{signal['Symbol']}, {timeframe}",
        timeframe=timeframe,
        overlays=CHART_OVERLAYS,
        relative_strength=True,
        signal=SignalMark(signal["Signal Date"], float(signal["High"]), float(signal["Low"]), short),
    ), height=620)
