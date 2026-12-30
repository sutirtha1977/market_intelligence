"""Large chart view of scan results: symbol list, chart and a signal data strip."""

from html import escape

import pandas as pd
import streamlit as st

from config.db_config import ASSET_CHOICE_MAP
from core.components import (
    Stat,
    empty_state,
    format_price,
    load_error,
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
from operations.common.queries import price_history_around
from services.scanners.registry import ScanDefinition

CHART_OVERLAYS = ("SMA 20", "SMA 50", BOLLINGER, VOLUME)
CHART_TIMEFRAME = "1d"  # daily bars, whatever timeframe the signal was found on
STUDIES = ("RSI", "RS", "OBV")
CHART_HEIGHT = 1100  # taller than most windows; the page scrolls
_BARS = {"1d": "Daily", "1wk": "Weekly", "1mo": "Monthly"}


def state_key(scan: ScanDefinition) -> str:
    """Session key of the latest result of a scan."""
    return f"scan_{scan.name}"


def last_day_of_signal(date: pd.Timestamp, timeframe: str) -> pd.Timestamp:
    """Last calendar day the signal bar covers. Weekly and monthly bars are dated at their start."""
    if timeframe == "1wk":
        return date + pd.Timedelta(days=6)
    if timeframe == "1mo":
        return date + pd.offsets.MonthEnd(0)
    return date


def reset_view(scan: ScanDefinition) -> None:
    """Return to the results list and forget the choices made for the previous run."""
    for name in ("chart", "pos", "year_pick"):
        st.session_state.pop(f"{scan.name}_{name}", None)


def open_chart(scan: ScanDefinition, position: int) -> None:
    """Show the workstation on one signal."""
    st.session_state[f"{scan.name}_chart"] = True
    st.session_state[f"{scan.name}_pos"] = int(position)
    st.session_state[f"{scan.name}_opened"] = st.session_state.get(f"{scan.name}_opened", 0) + 1


def _keep(source: str, target: str) -> None:
    """Copy a widget value to a key that survives while the widget is not drawn."""
    st.session_state[target] = st.session_state[source]


def _set(key: str, value) -> None:
    st.session_state[key] = value


def year_filter(scan: ScanDefinition, signals: pd.DataFrame, place: str) -> list[int]:
    """Year selector shared by the results list and the chart. Returns row positions."""
    years = sorted((int(y) for y in signals["Signal Date"].dt.year.unique()), reverse=True)
    everything = list(range(len(signals)))
    if len(years) < 2:
        return everything
    stored, widget = f"{scan.name}_year_pick", f"{scan.name}_year_{place}"
    counts = signals["Signal Date"].dt.year.value_counts()
    options = ["All", *years]
    current = st.session_state.get(stored, "All")
    st.session_state[widget] = current if current in options else "All"
    year = st.segmented_control(
        "Year", options, required=True, key=widget, on_change=_keep, args=(widget, stored),
        format_func=lambda y: f"{y} ({len(signals) if y == 'All' else counts[y]})",
    )
    st.session_state[stored] = year
    if year == "All":
        return everything
    return [i for i in everything if signals["Signal Date"].iat[i].year == year]


def _step(key: str, order: list[int], by: int) -> None:
    current = st.session_state[key]
    at = order.index(current) if current in order else 0
    st.session_state[key] = order[(at + by) % len(order)]


def render_workstation(scan: ScanDefinition, result: dict) -> None:
    """Symbol list on the left, a chart that fills the window, signal data below."""
    signals: pd.DataFrame = result["signals"].reset_index(drop=True)
    pos_key, list_key, data_key = (f"{scan.name}_{n}" for n in ("pos", "list", "data"))
    show_list = st.session_state.setdefault(list_key, True)
    show_data = st.session_state.setdefault(data_key, True)

    with st.container(key="scan_workstation"):
        opened = st.session_state.get(f"{scan.name}_opened", 0)
        if st.session_state.get(f"{scan.name}_scrolled") != opened:
            st.session_state[f"{scan.name}_scrolled"] = opened
            # Opening from far down the results list would otherwise start mid-chart.
            st.html(
                f"<script>/* {opened} */"
                "document.querySelector('[data-testid=stMain]')?.scrollTo(0, 0)</script>",
                unsafe_allow_javascript=True,
            )
        if show_list:
            rail, main = st.columns([1, 5], gap="small")
        else:
            rail, main = None, st.container()

        listed = shown = None
        if rail is not None:
            with rail:
                shown = year_filter(scan, signals, "rail")
                query = st.text_input(
                    "Find symbol", key=f"{scan.name}_find", placeholder="Find symbol",
                    label_visibility="collapsed",
                ).strip().upper()
                listed = [i for i in shown if query in str(signals["Symbol"].iat[i]).upper()]
        if shown is None:
            year = st.session_state.get(f"{scan.name}_year_pick", "All")
            shown = [
                i for i, date in enumerate(signals["Signal Date"])
                if year == "All" or date.year == year
            ] or list(range(len(signals)))

        if st.session_state.get(pos_key) not in shown:
            st.session_state[pos_key] = shown[0]
        position = st.session_state[pos_key]
        order = listed if listed and position in listed else shown

        if rail is not None:
            with rail, st.container(key="scan_list", height=600, border=False):
                if listed:
                    widget = f"{scan.name}_radio"
                    st.session_state[widget] = position if position in listed else None
                    st.radio(
                        "Signals", listed, key=widget, label_visibility="collapsed",
                        on_change=_keep, args=(widget, pos_key),
                        format_func=lambda i: (
                            f"**{signals['Symbol'].iat[i]}** · {signals['Signal Date'].iat[i]:%d %b %y}"
                        ),
                    )
                else:
                    st.caption("No symbol matches.")

        with main:
            _render_main(scan, signals, result["asset_key"], order, show_list, show_data)


def _render_main(
    scan: ScanDefinition,
    signals: pd.DataFrame,
    asset_key: str,
    order: list[int],
    show_list: bool,
    show_data: bool,
) -> None:
    pos_key = f"{scan.name}_pos"
    position = st.session_state[pos_key]
    signal = signals.iloc[position]
    rupee = "₹" if asset_key == next(iter(ASSET_CHOICE_MAP.values())) else ""
    bar_name = _BARS.get(signal["Signal Timeframe"], signal["Signal Timeframe"])

    with st.container(horizontal=True, vertical_alignment="center", gap="small", key="scan_toolbar"):
        st.button(
            "Results", key=f"{scan.name}_back", icon=":material/arrow_back:",
            on_click=_set, args=(f"{scan.name}_chart", False),
        )
        st.button(
            "Hide list" if show_list else "Show list", key=f"{scan.name}_list_toggle",
            on_click=_set, args=(f"{scan.name}_list", not show_list),
        )
        for label, icon, by, shortcut in (
            ("Previous", ":material/chevron_left:", -1, "Left"),
            ("Next", ":material/chevron_right:", 1, "Right"),
        ):
            st.button(
                label, key=f"{scan.name}_{label.lower()}", icon=icon, shortcut=shortcut,
                on_click=_step, args=(pos_key, order, by),
            )
        place = f"{order.index(position) + 1} of {len(order)}" if position in order else ""
        st.html(
            f'<div class="mi-symbol"><b>{escape(str(signal["Symbol"]))}</b>'
            f'<span>{rupee}{format_price(signal["Close"])}</span>'
            f'<small>{escape(scan.title)} · signal {signal["Signal Date"]:%d %b %Y} · {place}</small></div>'
        )
        widget, stored = f"{scan.name}_studies_pills", f"{scan.name}_studies"
        st.session_state[widget] = st.session_state.get(stored, list(STUDIES))
        studies = st.pills(
            "Studies", STUDIES, selection_mode="multi", key=widget, label_visibility="collapsed",
            on_change=_keep, args=(widget, stored), width="content",
        )
        st.button(
            "Hide data" if show_data else "Show data", key=f"{scan.name}_data_toggle",
            on_click=_set, args=(f"{scan.name}_data", not show_data),
        )

    signal_end = last_day_of_signal(signal["Signal Date"], signal["Signal Timeframe"])
    try:
        history = price_history_around(
            asset_key, int(signal["ID"]), CHART_TIMEFRAME, signal["Signal Date"],
            indicators=indicator_columns(CHART_OVERLAYS, relative_strength=True),
        )
    except Exception as exc:
        load_error("Price history", exc)
        return
    if history.empty:
        empty_state("No price history", "No daily bars are stored near this signal.")
        return

    with st.container(key="scan_chart"):
        render_price_chart(history, ChartSpec(
            title=f"{signal['Symbol']}, {CHART_TIMEFRAME}",
            timeframe=CHART_TIMEFRAME,
            overlays=CHART_OVERLAYS,
            relative_strength="RS" in studies,
            rsi="RSI" in studies,
            obv="OBV" in studies,
            delivery_labels=True,
            page_scroll=True,
            signal=SignalMark(
                signal_end, float(signal["High"]), float(signal["Low"]), scan.side == "Short"
            ),
        ), height=CHART_HEIGHT)

    if show_data:
        stats = [
            Stat(f"{bar_name} {name.lower()}", rupee + format_price(signal.get(name)))
            for name in ("Open", "High", "Low", "Close")
        ]
        delivery = history["deliv_per"].iat[signal_bar(history, signal_end)] \
            if "deliv_per" in history else None
        if delivery is not None and delivery > 0:
            day = history["date"].iat[signal_bar(history, signal_end)]
            stats.append(Stat(f"Delivery, {day:%d %b}", f"{delivery:.1f}%"))
        sector = signal.get("Sector")
        if isinstance(sector, str) and sector:
            stats.append(Stat("Sector", sector))
        cap = signal.get("Market Cap (Cr)")
        if cap is not None and pd.notna(cap):
            stats.append(Stat("Market cap (₹ Cr)", f"{cap:,.0f}"))
        stat_strip(stats)
