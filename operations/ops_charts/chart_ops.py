"""Chart workspace for any stored symbol."""

from html import escape

import pandas as pd
import streamlit as st

from config.db_config import ASSET_CHOICE_MAP
from core.components import empty_state, format_price, section_title, signed_tone
from database.equity.indicators import INDICATOR_COLUMNS
from operations.common.price_chart import (
    BOLLINGER,
    EXTRA_LINES,
    OVERLAYS,
    VOLUME,
    ChartSpec,
    render_price_chart,
)
from operations.common.queries import active_symbols, price_history, symbol_details, to_csv
from operations.ops_symbols.profile_format import format_field, is_missing

TIMEFRAMES = {"Daily": "1d", "Weekly": "1wk", "Monthly": "1mo"}
PANELS = ("RSI", "RS", "OBV")  # drawn under the price in this order
HEIGHTS = {"Tall": 1100, "Fit screen": 720}  # the stylesheet stretches these to the window
# Data table headings, in reading order. Unlisted columns follow under their stored names.
LABELS = {
    "date": "Date", "open": "Open", "high": "High", "low": "Low", "close": "Close",
    "volume": "Volume", "deliv_per": "Delivery %",
    **{f"ema_{n}": f"EMA {n}" for n in (3, 5, 7, 9, 10)},
    **{f"sma_{n}": f"SMA {n}" for n in (20, 50, 100, 200)},
    "sma_10_vol": "Volume SMA 10", "sma_20_vol": "Volume SMA 20",
    "rsi_3": "RSI 3", "rsi_9": "RSI 9", "rsi_14": "RSI 14", "rsi_10_ema_21": "RSI 10 of EMA 21",
    "ema_rsi_9_3": "EMA 3 of RSI 9", "ema_rsi_9_5": "EMA 5 of RSI 9",
    "wma_rsi_9_21": "WMA 21 of RSI 9",
    "bb_upper": "BB upper", "bb_middle": "BB middle", "bb_lower": "BB lower",
    "rs": "RS", "rs_ma": "RS average", "rs_slope": "RS slope",
    "rs_ma_rising": "RS rising", "rs_ma_falling": "RS falling",
    "obv": "OBV", "obv_sma_13": "OBV SMA 13", "obv_sma_21": "OBV SMA 21",
}
RETURNS = (("1W", pd.DateOffset(weeks=1)), ("1M", pd.DateOffset(months=1)),
           ("3M", pd.DateOffset(months=3)), ("1Y", pd.DateOffset(years=1)))
DEFAULT_OVERLAYS = ["SMA 20", "SMA 50", BOLLINGER, VOLUME]
# Range buttons only move the view; the whole stored history is always loaded.
RANGES = {
    "1d": (("3M", 63), ("6M", 126), ("1Y", 252), ("3Y", 756), ("5Y", 1260), ("All", 0)),
    "1wk": (("6M", 26), ("1Y", 52), ("3Y", 156), ("5Y", 260), ("All", 0)),
    "1mo": (("1Y", 12), ("3Y", 36), ("5Y", 60), ("10Y", 120), ("All", 0)),
}


def _symbol_label(row: dict) -> str:
    return f"{row['symbol']}  {row['name']}" if row["name"] else row["symbol"]


def _step(key: str, symbols: list[dict], by: int) -> None:
    current = st.session_state.get(key)
    at = symbols.index(current) if current in symbols else 0
    st.session_state[key] = symbols[(at + by) % len(symbols)]


def _controls() -> tuple | None:
    """One toolbar. Returns the choices, or None when there is nothing to chart."""
    with st.container(horizontal=True, vertical_alignment="center", gap="small", key="chart_toolbar"):
        asset_label = st.selectbox(
            "Market", list(ASSET_CHOICE_MAP), key="chart_asset", width=160,
            label_visibility="collapsed",
        )
        asset_key = ASSET_CHOICE_MAP[asset_label]
        try:
            symbols = active_symbols(asset_key)
        except Exception as exc:
            st.error(f"Symbols could not be read. {exc}")
            return None
        symbol_key = f"chart_symbol_{asset_key}"
        # One searchable picker: typing filters by ticker or company name.
        choice = st.selectbox(
            "Symbol", symbols, format_func=_symbol_label, label_visibility="collapsed",
            placeholder="Search a ticker or company", key=symbol_key, width=320,
        )
        for name, icon, by, shortcut in (
            ("Previous symbol", ":material/chevron_left:", -1, "Left"),
            ("Next symbol", ":material/chevron_right:", 1, "Right"),
        ):
            st.button(
                "", key=f"chart_step_{by}", icon=icon, help=name, shortcut=shortcut,
                disabled=not symbols, on_click=_step, args=(symbol_key, symbols, by),
            )
        st.space("stretch")
        timeframe = TIMEFRAMES[st.segmented_control(
            "Timeframe", list(TIMEFRAMES), default="Daily", required=True,
            key="chart_timeframe", width="content", label_visibility="collapsed",
        )]
        view = st.segmented_control(
            "View", ["Chart", "Data"], default="Chart", required=True,
            key="chart_view", width="content", label_visibility="collapsed",
        )
        with st.popover("Indicators", icon=":material/tune:"):
            overlays = st.pills(
                "On the price", OVERLAYS, selection_mode="multi",
                default=DEFAULT_OVERLAYS, key="chart_overlays",
            )
            panels = st.pills(
                "Panels", PANELS, selection_mode="multi", default=list(PANELS), key="chart_panels",
            )
            extra = st.pills(
                "More lines", list(EXTRA_LINES), selection_mode="multi", key="chart_extra",
                help="Volume averages need Volume. Other lines need their panel.",
            )
            style = st.segmented_control(
                "Price style", ["Candles", "Line"], default="Candles", required=True,
                key="chart_style",
            )
            height = st.segmented_control(
                "Chart height", list(HEIGHTS), default="Tall", required=True, key="chart_height",
            )

    if choice is None:
        empty_state(
            f"No active symbols in {asset_label}",
            "Refresh symbols in System admin to load this market.",
            "candlestick_chart",
        )
        return None
    return (asset_key, choice, timeframe, view, style, height,
            tuple(overlays), tuple(panels), tuple(extra))


def period_return(history: pd.DataFrame, offset: pd.DateOffset) -> float | None:
    """Percent change of the last close over a calendar span; None if history is too short."""
    earlier = history.loc[history["date"] <= history["date"].iat[-1] - offset, "close"].dropna()
    if earlier.empty or not earlier.iat[-1]:
        return None
    return float((history["close"].iat[-1] / earlier.iat[-1] - 1) * 100)


def _change(value: float | None) -> str:
    if value is None or value != value:
        return '<b>—</b>'
    tone = signed_tone(value)
    return f'<b class="mi-{tone}">{value:+.2f}%</b>' if tone else "<b>0.00%</b>"


def _range_bar(history: pd.DataFrame) -> str:
    """Where the last close sits between the 52-week low and high."""
    year = history[history["date"] > history["date"].iat[-1] - pd.DateOffset(weeks=52)]
    low, high, last = year["low"].min(), year["high"].max(), history["close"].iat[-1]
    if not high > low:
        return ""
    at = min(max((last - low) / (high - low) * 100, 0), 100)
    return (
        f'<div class="range"><span>52-week range</span><div><small>{format_price(low)}</small>'
        f'<i><em style="left:{at:.1f}%"></em></i><small>{format_price(high)}</small></div></div>'
    )


def versus_average(values: pd.Series, bars: int = 20) -> float | None:
    """Last value as a multiple of the average of the bars before it."""
    earlier = values.iloc[-bars - 1:-1]
    average = earlier[earlier > 0].mean()
    if pd.isna(average) or not average or pd.isna(values.iat[-1]):
        return None
    return float(values.iat[-1] / average)


def trend_reading(last: pd.Series) -> str:
    """Which simple moving averages the last close is above and below."""
    sides: dict[str, list[str]] = {"Above": [], "Below": []}
    for length in (20, 50, 100, 200):
        average = last.get(f"sma_{length}")
        if pd.notna(average):
            sides["Above" if last["close"] > average else "Below"].append(str(length))
    text = "; ".join(
        f"{side.lower()} SMA {', '.join(found)}" for side, found in sides.items() if found
    )
    return text[:1].upper() + text[1:]


def _against(value, average) -> str:
    """'above' or 'below' its average, or '' when there is nothing to compare with."""
    if pd.isna(value) or pd.isna(average) or (not average and value):
        return ""
    return "above" if value > average else "below"


def indicator_readings(history: pd.DataFrame, timeframe: str) -> list[tuple[str, str]]:
    """The latest bar in words. Describes stored values only; it is not advice."""
    last = history.iloc[-1]
    readings = []
    if trend := trend_reading(last):
        readings.append(("Trend", trend))
    rsi = last.get("rsi_9")
    if pd.notna(rsi):
        side = _against(rsi, last.get("wma_rsi_9_21"))
        readings.append(("RSI 9", f"{rsi:.1f}" + (f", {side} its average" if side else "")))
    rs = last.get("rs")
    if pd.notna(rs):
        side = _against(rs, last.get("rs_ma"))
        readings.append(("Relative strength", f"{rs:.2f}" + (f", {side} its average" if side else "")))
    if side := _against(last.get("obv"), last.get("obv_sma_13")):
        readings.append(("OBV", f"{side.title()} its 13 average"))
    volume = versus_average(history["volume"])
    if volume is not None and last["volume"] > 0:
        readings.append(("Volume", f"{volume:.1f}× the 20-bar average"))
    delivery = history["deliv_per"]
    if timeframe == "1d" and pd.notna(delivery.iat[-1]) and delivery.iat[-1] > 0:
        earlier = delivery.iloc[-21:-1]
        average = earlier[earlier > 0].mean()
        note = f", 20-day average {average:.1f}%" if pd.notna(average) else ""
        readings.append(("Delivery", f"{delivery.iat[-1]:.1f}%{note}"))
    return readings


def _quote(choice: dict, history: pd.DataFrame) -> str:
    """Symbol, last close and the change on the latest bar."""
    last = history.iloc[-1]
    previous = history["close"].iat[-2] if len(history) > 1 else None
    day = (last["close"] / previous - 1) * 100 if previous else None
    name = f"{choice['name']}, " if choice["name"] else ""
    return (
        f'<div class="mi-symbol mi-quote"><b>{escape(choice["symbol"])}</b>'
        f'<span>{format_price(last["close"])}</span>{_change(day)}'
        f'<small>{escape(name)}close on {last["date"]:%d %b %Y}</small></div>'
    )


def _rows(title: str, rows: list[tuple[str, str]]) -> str:
    """A titled list for the side panel. Values are HTML, already escaped."""
    if not rows:
        return ""
    body = "".join(f"<div><span>{label}</span>{value}</div>" for label, value in rows)
    return f'<section><p>{title}</p>{body}</section>'


def _company(asset_key: str, symbol_id: int) -> list[tuple[str, str]]:
    """Sector and two valuation figures, where a profile is stored."""
    try:
        details = symbol_details(asset_key, symbol_id) or {}
    except Exception:
        return []
    fields = (("Sector", "sector"), ("Market cap", "marketCap"), ("Trailing P/E", "trailingPE"))
    return [
        (label, f"<b>{escape(format_field(column, details[column]))}</b>")
        for label, column in fields if not is_missing(details.get(column))
    ]


def _side(asset_key: str, choice: dict, history: pd.DataFrame, timeframe: str) -> str:
    """Indicator readings, returns with the 52-week range, then the company."""
    readings = [(label, f"<b>{escape(text)}</b>")
                for label, text in indicator_readings(history, timeframe)]
    returns = [
        (label, _change(period_return(history, offset)))
        for label, offset in RETURNS
        if not (timeframe == "1mo" and label == "1W")
    ]
    ranged = _range_bar(history)
    return (
        '<div class="mi-side">'
        + _rows("What the indicators say", readings)
        + _rows("Returns", returns).replace("</section>", f"{ranged}</section>")
        + _rows("Company", _company(asset_key, choice["symbol_id"]))
        + "</div>"
    )


def render_chart_operations() -> None:
    header = st.container(key="chart_header", gap=None)
    with header:
        controls = _controls()
    if controls is None:
        return
    asset_key, choice, timeframe, view, style, height, overlays, panels, extra = controls
    try:
        history = price_history(
            asset_key, choice["symbol_id"], timeframe, indicators=tuple(INDICATOR_COLUMNS),
        )
    except Exception as exc:
        st.error(f"Price history could not be read. {exc}")
        return
    if history.empty:
        empty_state(
            f"No {timeframe} prices for {choice['symbol']}",
            "Update its price data in System admin, or try another timeframe.",
            "candlestick_chart",
        )
        return

    header.html(_quote(choice, history))
    main_column, side_column = st.columns([3.6, 1], gap="small")
    with side_column, st.container(key="panel_chart_side"):
        st.html(_side(asset_key, choice, history, timeframe))
    with main_column:
        if view == "Data":
            _data(choice["symbol"], timeframe, history)
            return
        has_volume = bool((history["volume"].fillna(0) > 0).any())
        with st.container(key="chart_main" if height == "Tall" else "chart_fit"):
            render_price_chart(history, ChartSpec(
                title=f"{choice['symbol']}, {timeframe}",
                timeframe=timeframe,
                overlays=overlays,
                line_style=style == "Line",
                rsi="RSI" in panels,
                relative_strength="RS" in panels and bool(history["rs"].notna().any()),
                obv="OBV" in panels,
                volume_studies=has_volume,
                delivery_labels=timeframe == "1d",
                extra_lines=extra,
                ranges=RANGES[timeframe],
                zoom_controls=True,
                page_scroll=height == "Tall",
            ), height=HEIGHTS[height])


def _column(name: str):
    label = LABELS.get(name, name)
    if name == "date":
        return st.column_config.DateColumn(label, format="DD MMM YYYY", pinned=True)
    if name in ("rs_ma_rising", "rs_ma_falling"):
        return st.column_config.CheckboxColumn(label)
    if name == "volume" or name.startswith(("obv", "sma_10_vol", "sma_20_vol")):
        return st.column_config.NumberColumn(label, format="localized")
    return st.column_config.NumberColumn(label, format="%.2f")


def _data(symbol: str, timeframe: str, history: pd.DataFrame) -> None:
    """Every stored price and indicator value, newest first."""
    newest_first = history.iloc[::-1]
    with st.container(key="panel_chart_data"):
        section_title("Prices and indicators", f"{len(history):,} bars since {history['date'].iat[0]:%b %Y}")
        order = [name for name in LABELS if name in newest_first]
        order += [name for name in newest_first if name not in LABELS]
        st.dataframe(
            newest_first, hide_index=True, height=620, column_order=order,
            column_config={name: _column(name) for name in order},
            alt=f"{symbol} prices and indicators",
        )
        st.download_button(
            "Download CSV", lambda: to_csv(newest_first), f"{symbol}_{timeframe}.csv",
            "text/csv", icon=":material/download:", on_click="ignore",
        )
