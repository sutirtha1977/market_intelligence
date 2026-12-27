"""Interactive price chart used by every page that plots a symbol.

Renders TradingView's Lightweight Charts. Python describes the panes, lines
and levels; `price_chart.html` draws them, so pages never carry chart code.
"""

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import pandas as pd
import streamlit as st

from core.components import display_decimals
from core.tokens import active_palette, active_series

LIBRARY = (
    "https://cdn.jsdelivr.net/npm/lightweight-charts@5.2.0/"
    "dist/lightweight-charts.standalone.production.js"
)
# Hash of the published file: the browser refuses anything else.
INTEGRITY = "sha384-q1KYLSKHgBnW5tWYGGR8+6YV4/iPy31dILoF2I1OD7XiVUvHEp/TaxIQVmB0j3R2"

HEIGHT = 760

# Optional lines a page can add: label -> (column, pane, categorical slot).
EXTRA_LINES = {
    "RSI 3": ("rsi_3", "rsi", 2),
    "RSI 14": ("rsi_14", "rsi", 3),
    "RSI 10 of EMA 21": ("rsi_10_ema_21", "rsi", 4),
    "EMA 5 of RSI 9": ("ema_rsi_9_5", "rsi", 6),
    "OBV SMA 21": ("obv_sma_21", "obv", 6),
    "Volume SMA 10": ("sma_10_vol", "volume", 0),
    "Volume SMA 20": ("sma_20_vol", "volume", 6),
}

# Bars per calendar span, so "1Y" means one year on every timeframe.
RANGES = {
    "1d": (("3M", 63), ("6M", 126), ("1Y", 252), ("All", 0)),
    "1wk": (("3M", 13), ("6M", 26), ("1Y", 52), ("All", 0)),
    "1mo": (("1Y", 12), ("3Y", 36), ("5Y", 60), ("All", 0)),
}
DEFAULT_RANGE = {"1d": 1, "1wk": 2, "1mo": 2}

# label -> (column, categorical slot or None for text ink, line width).
# Slots are fixed per line, so toggling one never recolours the others.
MOVING_AVERAGES = {
    "EMA 3": ("ema_3", 0, 1),
    "EMA 5": ("ema_5", 1, 1),
    "EMA 7": ("ema_7", 2, 1),
    "EMA 9": ("ema_9", 3, 1),
    "EMA 10": ("ema_10", 4, 1),
    "SMA 20": ("sma_20", 6, 2),
    "SMA 50": ("sma_50", 1, 2),
    "SMA 100": ("sma_100", 5, 2),
    "SMA 200": ("sma_200", None, 2),
}
BOLLINGER = "Bollinger bands"
VOLUME = "Volume"
OVERLAYS = (*MOVING_AVERAGES, BOLLINGER, VOLUME)

_RSI_COLUMNS = ("rsi_9", "ema_rsi_9_3", "wma_rsi_9_21")
_RS_COLUMNS = ("rs", "rs_ma")
_OBV_COLUMNS = ("obv", "obv_sma_13")


@dataclass(frozen=True)
class SignalMark:
    """A scanner signal to mark on the chart."""

    date: pd.Timestamp
    high: float | None
    low: float | None
    short: bool


@dataclass(frozen=True)
class ChartSpec:
    """What to draw."""

    title: str
    timeframe: str
    overlays: tuple[str, ...] = ()
    line_style: bool = False
    relative_strength: bool = False
    signal: SignalMark | None = field(default=None)
    volume_studies: bool = True  # False for markets without volume, such as forex
    delivery_labels: bool = False  # delivery % written above each candle (India equity daily)
    rsi: bool = True  # False hides the RSI pane
    obv: bool = True  # False hides the OBV pane; volume bars stay
    page_scroll: bool = False  # the wheel scrolls the page; Ctrl or pinch zooms the chart
    extra_lines: tuple[str, ...] = ()  # names from EXTRA_LINES
    ranges: tuple[tuple[str, int], ...] = ()  # replaces the timeframe's range buttons
    zoom_controls: bool = False  # zoom, scroll and reset buttons over the chart
    # (column, colour) pairs that replace the default price line colours.
    # Colours are "green", "red", "blue" or "black", and follow the theme.
    line_colors: tuple[tuple[str, str], ...] = ()


def indicator_columns(overlays: tuple[str, ...], relative_strength: bool) -> tuple[str, ...]:
    """Indicator columns the chart needs, so queries read nothing else."""
    columns = [MOVING_AVERAGES[name][0] for name in overlays if name in MOVING_AVERAGES]
    if BOLLINGER in overlays:
        columns += ["bb_upper", "bb_middle", "bb_lower"]
    columns += _RSI_COLUMNS
    if relative_strength:
        columns += _RS_COLUMNS
    columns += _OBV_COLUMNS
    return tuple(dict.fromkeys(columns))


def signal_bar(history: pd.DataFrame, when: pd.Timestamp) -> int:
    """Position of the last bar on or before `when` (0 if none)."""
    return max(int((history["date"] <= when).sum()) - 1, 0)


def _line(key: str, label: str, color: str, width: int = 1, last: bool = False) -> dict:
    return {"key": key, "label": label, "color": color, "width": width, "last": last}


def build_payload(
    history: pd.DataFrame,
    spec: ChartSpec,
    palette: dict[str, str],
    series: tuple[str, ...],
) -> dict:
    """Translate a spec and price history into the template's data object."""
    rows = history.dropna(subset=["open", "high", "low", "close"])
    if rows.empty:
        raise ValueError("No valid price rows to chart")
    ink, muted = palette["text"], palette["muted"]

    price_lines = [
        _line(column, label, ink if slot is None else series[slot], width)
        for label, (column, slot, width) in MOVING_AVERAGES.items()
        if label in spec.overlays
    ]
    if BOLLINGER in spec.overlays:
        price_lines += [
            _line("bb_upper", "BB upper", muted),
            _line("bb_lower", "BB lower", muted),
        ]
        if "SMA 20" not in spec.overlays:  # the middle band is the SMA 20
            price_lines.append(_line("bb_middle", "BB middle", muted))
    named = {"green": palette["up"], "red": palette["down"], "blue": series[0], "black": ink}
    chosen = {column: named[name] for column, name in spec.line_colors}
    for line in price_lines:
        line["color"] = chosen.get(line["key"], line["color"])
    levels, marker = [], None
    if spec.signal:
        levels = [
            {"price": spec.signal.high, "color": palette["up"], "title": "Signal high", "solid": True},
            {"price": spec.signal.low, "color": palette["down"], "title": "Signal low", "solid": True},
        ]
        bar = rows.iloc[signal_bar(rows, spec.signal.date)]
        marker = {"time": f"{bar['date']:%Y-%m-%d}", "short": spec.signal.short}

    panes = [{"weight": 52, "lines": price_lines, "levels": levels}]
    if spec.rsi:
        panes.append({
            "weight": 18,
            "range": [0, 100],
            "lines": [
                _line("rsi_9", "RSI 9", ink, 2, last=True),
                _line("ema_rsi_9_3", "EMA 3", series[0]),
                _line("wma_rsi_9_21", "WMA 21", series[1]),
            ],
            "levels": [{"price": p, "color": muted} for p in (30, 50, 70)],
        })
    if spec.relative_strength:
        panes.append({
            "weight": 15,
            "lines": [
                _line("rs", "RS", series[0], 2, last=True),
                _line("rs_ma", "RS average", series[1]),
            ],
            "levels": [{"price": 0, "color": muted, "solid": True}],
        })
    if spec.volume_studies and spec.obv:
        panes.append({
            "weight": 15,
            "compact": True,
            "lines": [
                _line("obv", "OBV", series[0], 2, last=True),
                _line("obv_sma_13", "OBV SMA 13", series[1]),
            ],
        })

    volume_lines = []
    by_pane = {"rsi": "RSI 9", "obv": "OBV"}
    for label, (column, pane_name, slot) in EXTRA_LINES.items():
        if label not in spec.extra_lines:
            continue
        line = _line(column, label, series[slot])
        if pane_name == "volume":
            if spec.volume_studies and VOLUME in spec.overlays:
                volume_lines.append(line)
            continue
        for pane in panes:
            if pane["lines"] and pane["lines"][0]["label"] == by_pane[pane_name]:
                pane["lines"].append(line)

    # 0 means NSE published no figure, so it is left blank rather than shown as 0.
    delivery = spec.delivery_labels and "deliv_per" in rows and bool((rows["deliv_per"] > 0).any())
    used = ["open", "high", "low", "close", "volume"]
    if delivery:
        used.append("deliv_per")
        rows = rows.assign(deliv_per=rows["deliv_per"].where(rows["deliv_per"] > 0))
    used += [line["key"] for pane in panes for line in pane["lines"]]
    used += [line["key"] for line in volume_lines]
    records = rows[list(dict.fromkeys(used))].copy()
    records.insert(0, "time", rows["date"].dt.strftime("%Y-%m-%d"))
    return {
        "title": spec.title,
        "theme": palette,
        "style": "line" if spec.line_style else "candles",
        "volume": spec.volume_studies and VOLUME in spec.overlays,
        "delivery": delivery,
        "pageScroll": spec.page_scroll,
        "zoomControls": spec.zoom_controls,
        "volumeLines": volume_lines,
        "decimals": display_decimals(rows[["open", "high", "low", "close"]].to_numpy().ravel()),
        "rows": json.loads(records.to_json(orient="records")),
        "panes": panes,
        "marker": marker,
        "ranges": spec.ranges or RANGES[spec.timeframe],
        "range": DEFAULT_RANGE[spec.timeframe],
    }


@lru_cache(maxsize=1)
def _template() -> str:
    page = Path(__file__).with_name("price_chart.html").read_text(encoding="utf-8")
    return page.replace("__LIBRARY__", LIBRARY).replace("__INTEGRITY__", INTEGRITY)


def render_page(payload: dict) -> str:
    """Embed the payload. `<` is escaped so data cannot close the script tag."""
    data = json.dumps(payload).replace("<", "\\u003c")
    return _template().replace("__DATA__", data)


def render_price_chart(history: pd.DataFrame, spec: ChartSpec, height: int = HEIGHT) -> None:
    """Draw the chart in the active theme."""
    payload = build_payload(history, spec, active_palette(), active_series())
    st.iframe(render_page(payload), height=height, alt=f"Price chart for {spec.title}")
