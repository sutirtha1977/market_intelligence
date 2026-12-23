"""Signal chart for the scanner pages."""

from typing import Any

import html

import pandas as pd
import streamlit as st

from core.styles import COLOR_MAP, FONT_FAMILY, THEME
from services.equity.yahoo.yahoo_data_service import fetch_asset_data_around_date


def _signal_bar(dates: pd.Series, signal_date: pd.Timestamp) -> int:
    """Index of the last bar on or before the signal date."""
    on_or_before = int((dates <= signal_date).sum())
    return max(on_or_before - 1, 0)


def _price_indicator_spec(
    data: pd.DataFrame,
    timeframe: str,
    signal_date: pd.Timestamp,
    signal_high: float | None,
    signal_low: float | None,
    side: str = "Long",
) -> dict[str, Any]:
    """Four aligned panels: price, RSI, relative strength and OBV."""

    values = [
        "open", "high", "low", "close", "bb_upper", "bb_middle", "bb_lower",
        "sma_50", "rsi_9", "ema_rsi_9_3", "wma_rsi_9_21", "rs", "rs_ma", "obv",
    ]
    missing = {"date", *values}.difference(data.columns)
    if missing:
        raise ValueError(f"Missing chart data columns: {sorted(missing)}")

    frame = data[["date", *values]].copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame[values] = frame[values].apply(pd.to_numeric, errors="coerce")
    frame = (
        frame.dropna(subset=["date", "open", "high", "low", "close"])
        .sort_values("date", kind="stable")
        .reset_index(drop=True)
    )
    if frame.empty:
        raise ValueError(f"No valid {timeframe.lower()} price rows to chart")

    index = _signal_bar(frame["date"], pd.Timestamp(signal_date))
    frame["date"] = frame["date"].dt.strftime("%Y-%m-%d")

    peak = frame["obv"].abs().max()
    divisor, unit = next(
        ((d, u) for d, u in ((1e9, "billions"), (1e6, "millions"), (1e3, "thousands"))
         if pd.notna(peak) and peak >= d),
        (1, "units"),
    )
    frame["obv"] = frame["obv"] / divisor
    frame["bb_width"] = frame["bb_upper"] - frame["bb_lower"]
    frame[values + ["bb_width"]] = frame[values + ["bb_width"]].round(2)

    bar = frame.iloc[index]
    signal_day = bar["date"]

    muted = COLOR_MAP["text-muted"]
    grid_line = COLOR_MAP["border-light"]
    up, down = COLOR_MAP["bullish"], COLOR_MAP["bearish"]
    blue, orange = COLOR_MAP["blue-60"], COLOR_MAP["orange-50"]
    ink = THEME["text"]

    # (top, height) in pixels for each panel
    panels = [(44, 344), (428, 82), (540, 70), (640, 60)]

    def heading(top: int, name: str, readings: list[tuple[str, str, str]]):
        """Panel title doubling as its legend, with values at the signal bar."""
        rich = {"name": {"fontWeight": 600, "fontSize": 12, "color": ink}}
        text = "{name|" + name + "}"
        for i, (label, column, color) in enumerate(readings):
            value = "n/a" if pd.isna(bar[column]) else f"{bar[column]:,.2f}"
            rich[f"s{i}"] = {"fontSize": 11, "color": color}
            text += "   {s%d|%s %s}" % (i, label, value)
        return {"text": text, "left": 8, "top": top, "padding": 0,
                "textStyle": {"rich": rich}}

    def x_axis(i: int) -> dict[str, Any]:
        last = i == len(panels) - 1
        return {
            "type": "category",
            "gridIndex": i,
            "boundaryGap": True,
            "axisTick": {"show": False},
            "axisLine": {"lineStyle": {"color": grid_line}},
            "axisLabel": {"show": last, "color": muted, "fontSize": 10,
                          "hideOverlap": True},
        }

    def y_axis(i: int, **extra: Any) -> dict[str, Any]:
        return {
            "type": "value",
            "gridIndex": i,
            "position": "right",
            "scale": True,
            "splitNumber": 5 if i == 0 else 2,
            "axisLine": {"show": False},
            "axisTick": {"show": False},
            "axisLabel": {"color": muted, "fontSize": 10},
            "splitLine": {"lineStyle": {"color": grid_line, "opacity": 0.6}},
            **extra,
        }

    def line(column: str, name: str, panel: int, color: str,
             width: float = 1.5, **extra: Any) -> dict[str, Any]:
        return {
            "type": "line",
            "name": name,
            "xAxisIndex": panel,
            "yAxisIndex": panel,
            "encode": {"x": "date", "y": column, "tooltip": [column]},
            "showSymbol": False,
            "color": color,
            "lineStyle": {"color": color, "width": width},
            "emphasis": {"disabled": True},
            **extra,
        }

    def guides(extra: list[dict] | None = None, label: bool = False) -> dict:
        """Signal-date rule, plus any horizontal levels for the panel."""
        rule = {
            "xAxis": signal_day,
            "label": {"show": label, "formatter": "Signal", "position": "end",
                      "color": ink, "fontSize": 10},
            "lineStyle": {"color": ink, "type": "dashed", "opacity": 0.45},
        }
        return {"silent": True, "symbol": "none", "animation": False,
                "data": [rule, *(extra or [])]}

    def level(value: float, color: str, text: str = "") -> dict[str, Any]:
        return {
            "yAxis": value,
            "label": {"show": bool(text), "formatter": text, "color": color,
                      "position": "insideStartTop", "fontSize": 10},
            "lineStyle": {"color": color, "type": "solid", "width": 1,
                          "opacity": 0.75},
        }

    levels = [
        level(v, c, f"{t} {v:,.2f}")
        for v, c, t in ((signal_high, up, "Signal high"),
                        (signal_low, down, "Signal low"))
        if v is not None
    ]

    short = side == "Short"
    marker = {
        "silent": True,
        "symbol": "triangle",
        "symbolSize": 11,
        "symbolRotate": 180 if short else 0,
        "symbolOffset": [0, -14 if short else 14],
        "itemStyle": {"color": down if short else up},
        "label": {"show": False},
        "data": [{"coord": [signal_day, float(bar["high" if short else "low"])]}],
    }

    # Open on roughly the last year of bars, always including the signal
    start = max(min(len(frame) - 52, index - 12), 0)
    zoom = {"xAxisIndex": [0, 1, 2, 3], "startValue": start,
            "endValue": len(frame) - 1}

    band = {"stack": "bb", "tooltip": {"show": False}, "silent": True}

    return {
        "dataset": {"source": frame},
        "animation": False,
        "textStyle": {"fontFamily": FONT_FAMILY},
        "title": [
            heading(8, f"Price, {timeframe.lower()}", [
                ("Close", "close", ink), ("SMA 50", "sma_50", orange),
                ("BB mid", "bb_middle", blue)]),
            heading(406, "RSI", [
                ("RSI 9", "rsi_9", ink), ("EMA 3", "ema_rsi_9_3", up),
                ("WMA 21", "wma_rsi_9_21", down)]),
            heading(520, "Relative strength", [
                ("RS", "rs", up), ("Average", "rs_ma", down)]),
            heading(620, f"OBV, {unit}", [("OBV", "obv", orange)]),
        ],
        "tooltip": {
            "trigger": "axis",
            "confine": True,
            "backgroundColor": THEME["surface"],
            "borderColor": THEME["border"],
            "padding": [8, 12],
            "textStyle": {"color": ink, "fontSize": 11},
            "axisPointer": {"type": "cross",
                            "lineStyle": {"color": muted, "type": "dashed"},
                            "crossStyle": {"color": muted}},
        },
        "axisPointer": {"link": [{"xAxisIndex": "all"}]},
        "dataZoom": [
            {"type": "inside", **zoom},
            {"type": "slider", "bottom": 6, "height": 22, "left": 8,
             "right": 64, "borderColor": grid_line, "showDetail": False,
             "brushSelect": False, **zoom},
        ],
        "grid": [{"left": 8, "right": 64, "top": t, "height": h,
                  "containLabel": False} for t, h in panels],
        "xAxis": [x_axis(i) for i in range(4)],
        "yAxis": [y_axis(0), y_axis(1, min=0, max=100, scale=False),
                  y_axis(2), y_axis(3)],
        "series": [
            {
                "type": "candlestick",
                "name": "Price",
                "xAxisIndex": 0,
                "yAxisIndex": 0,
                "encode": {"x": "date", "y": ["open", "close", "low", "high"]},
                "barMaxWidth": 12,
                "z": 3,
                "itemStyle": {"color": up, "color0": down,
                              "borderColor": up, "borderColor0": down},
                "markLine": guides(levels, label=True),
                "markPoint": marker,
            },
            line("bb_lower", "BB lower", 0, blue, 0.8,
                 **{**band, "silent": True}),
            line("bb_width", "BB band", 0, blue, 0, stack="bb",
                 tooltip={"show": False},
                 areaStyle={"color": blue, "opacity": 0.07}),
            line("bb_upper", "BB upper", 0, blue, 0.8),
            line("bb_middle", "BB middle", 0, blue, 1,
                 lineStyle={"color": blue, "width": 1, "type": "dashed"}),
            line("sma_50", "SMA 50", 0, orange, 1.8),
            line("rsi_9", "RSI 9", 1, ink, 1.4,
                 markLine=guides([level(30, muted), level(70, muted)])),
            line("ema_rsi_9_3", "EMA 3", 1, up, 1.2),
            line("wma_rsi_9_21", "WMA 21", 1, down, 1.2),
            line("rs", "RS", 2, up, markLine=guides([level(0, muted)])),
            line("rs_ma", "RS average", 2, down, 1.2),
            line("obv", "OBV", 3, orange, markLine=guides(),
                 areaStyle={"color": orange, "opacity": 0.08, "origin": "start"}),
        ],
    }


def _since_signal(
    data: pd.DataFrame,
    signal_date: pd.Timestamp,
    side: str,
) -> list[tuple[str, str]]:
    """Headline numbers: how price has moved since the signal bar."""
    frame = data.assign(
        date=pd.to_datetime(data["date"], errors="coerce"),
        close=pd.to_numeric(data["close"], errors="coerce"),
    ).dropna(subset=["date", "close"]).sort_values("date")
    if frame.empty:
        return []

    entry = frame["close"].iloc[_signal_bar(frame["date"], signal_date)]
    latest = frame["close"].iloc[-1]
    move = (latest / entry - 1) * 100 if entry else 0.0
    if side == "Short":
        move = -move

    return [
        (f"Move in {side.lower()} direction", f"{move:+.2f}%"),
        ("Signal bar close", f"{entry:,.2f}"),
        ("Last close shown", f"{latest:,.2f}"),
        ("Shown up to", frame["date"].iloc[-1].strftime("%d-%b-%Y")),
    ]


@st.cache_data(ttl="15m", show_spinner=False)
def _load_signal_chart_data(symbol_id: int, asset_key: str, signal_date: str) -> pd.DataFrame:
    return fetch_asset_data_around_date(
        symbol_id=symbol_id, asset_key=asset_key, date=signal_date,
        daysahead=300, daysback=300,
    )


def summary_strip(cells: list[tuple[str, str]]) -> str:
    body = "".join(
        f'<div class="sc-cell"><div class="sc-label">{html.escape(label)}</div>'
        f'<div class="sc-val">{html.escape(value)}</div></div>'
        for label, value in cells
    )
    return f'<div class="sc-strip">{body}</div>'


def _number(value: Any) -> float | None:
    number = pd.to_numeric(value, errors="coerce")
    return float(number) if pd.notna(number) else None


def render_chart_pane(
    signal: pd.Series | None,
    symbol: str | None,
    symbol_id: Any,
    signal_date: Any,
    asset_key: str | None,
    side: str,
    key_prefix: str,
) -> None:
    """Heading, data loading, summary numbers and chart for one signal."""
    st.markdown("#### Price chart")
    if signal is None:
        st.caption("Select a signal row to see its chart.")
        return

    symbol_id = _number(symbol_id)
    if symbol_id is None:
        st.error("The selected signal has no valid symbol ID.")
        return
    if signal_date is None or pd.isna(signal_date):
        st.error("The selected signal has no valid signal date.")
        return
    if not asset_key:
        st.error("The asset type is unavailable. Run the scan again.")
        return

    signal_date = pd.Timestamp(signal_date)
    label = f"{symbol or int(symbol_id)}, signal on {signal_date:%d-%b-%Y}"
    st.caption(label)

    try:
        with st.spinner("Loading price history..."):
            data = _load_signal_chart_data(
                int(symbol_id), asset_key, signal_date.date().isoformat()
            )
        weekly = data.loc[data["timeframe"] == "1wk"]
        if weekly.empty:
            st.info("No weekly price history found for this signal.")
            return

        spec = _price_indicator_spec(
            weekly, "Weekly", signal_date,
            _number(signal.get("signal_high")), _number(signal.get("signal_low")),
            side,
        )
        with st.container(border=True):
            st.markdown(
                summary_strip(_since_signal(weekly, signal_date, side)),
                unsafe_allow_html=True,
            )
            st.echarts_chart(
                spec, width="stretch", height=760,
                key=f"{key_prefix}_{int(symbol_id)}_{signal_date:%Y%m%d}",
                alt=f"Weekly price, RSI, relative strength and OBV for {label}",
            )
    except Exception as e:
        st.error(f"Could not load the chart: {e}")