"""Chart workspace for any stored symbol."""

import streamlit as st

from config.db_config import ASSET_CHOICE_MAP
from core.components import empty_state
from operations.common.price_chart import (
    OVERLAYS,
    ChartSpec,
    indicator_columns,
    render_price_chart,
)
from operations.common.queries import active_symbols, price_history

TIMEFRAMES = {"Daily": "1d", "Weekly": "1wk", "Monthly": "1mo"}
BARS = 500


def _symbol_label(row: dict) -> str:
    return f"{row['symbol']}  {row['name']}" if row["name"] else row["symbol"]


def render_chart_operations() -> None:
    with st.container(key="panel_chart_controls"):
        asset_col, symbol_col, frame_col, style_col = st.columns([1.1, 2.2, 1.2, 1.1])
        asset_label = asset_col.selectbox("Market", list(ASSET_CHOICE_MAP), key="chart_asset")
        asset_key = ASSET_CHOICE_MAP[asset_label]
        try:
            symbols = active_symbols(asset_key)
        except Exception as exc:
            st.error(f"Symbols could not be read. {exc}")
            return
        # One searchable picker: typing filters by ticker or company name.
        choice = symbol_col.selectbox(
            "Symbol", symbols, format_func=_symbol_label,
            placeholder="Type a ticker or name", key=f"chart_symbol_{asset_key}",
        )
        timeframe = TIMEFRAMES[frame_col.segmented_control(
            "Timeframe", list(TIMEFRAMES), default="Daily", required=True, key="chart_timeframe",
        )]
        style = style_col.segmented_control(
            "Style", ["Candles", "Line"], default="Candles", required=True, key="chart_style",
        )
        overlays = tuple(st.pills(
            "Overlays", OVERLAYS, selection_mode="multi", key="chart_overlays",
        ))

    if choice is None:
        empty_state(
            f"No active symbols in {asset_label}",
            "Refresh symbols in System admin to load this market.",
            "candlestick_chart",
        )
        return
    try:
        history = price_history(
            asset_key, choice["symbol_id"], timeframe,
            bars=BARS, indicators=indicator_columns(overlays, relative_strength=False),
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
    render_price_chart(history, ChartSpec(
        title=f"{choice['symbol']}, {timeframe}",
        timeframe=timeframe,
        overlays=overlays,
        line_style=style == "Line",
    ))
