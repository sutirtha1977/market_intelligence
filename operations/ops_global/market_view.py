"""One market or index universe: sortable table, with a chart for the selected row."""

import pandas as pd
import streamlit as st

from config.db_config import FOREX, GLOBAL_INDEX, NSE_INDEX
from core.components import empty_state, format_price, section_title
from core.tokens import active_palette
from operations.common.price_chart import (
    BOLLINGER,
    ChartSpec,
    indicator_columns,
    render_price_chart,
)
from operations.common.queries import global_market_table, price_history, to_csv
from services.market.global_market_service import PERIODS

ALL = "All"
TIMEFRAMES = {"Daily": "1d", "Weekly": "1wk", "Monthly": "1mo"}
CHART_OVERLAYS = ("SMA 50", "SMA 200", BOLLINGER)
CHART_COLORS = (
    ("sma_50", "green"),
    ("sma_200", "red"),
    ("bb_upper", "blue"),
    ("bb_lower", "blue"),
    ("bb_middle", "black"),
)
BARS = 500


def _trend(close: pd.Series, average: pd.Series) -> pd.Series:
    side = (close > average).map({True: "Above", False: "Below"})
    return side.where(average.notna())


def _table(frame: pd.DataFrame) -> pd.DataFrame:
    table = frame[["name", "symbol", "group", "close", "date", *PERIODS, "from_high", "rsi_14"]].assign(
        sma_50=_trend(frame["close"], frame["sma_50"]),
        sma_200=_trend(frame["close"], frame["sma_200"]),
    )
    return table if table["group"].any() else table.drop(columns="group")


def _style(table: pd.DataFrame):
    palette = active_palette()

    def signed(value: float) -> str:
        if pd.isna(value) or value == 0:
            return ""
        return f"color:{palette['up' if value > 0 else 'down']}"

    def trend(side: str) -> str:
        if pd.isna(side):
            return ""
        return f"color:{palette['up' if side == 'Above' else 'down']}"

    return (
        table.style.map(signed, subset=list(PERIODS))
        .map(trend, subset=["sma_50", "sma_200"])
        .format(format_price, subset=["close"])
        .format("{:+.2f}%", subset=[*PERIODS, "from_high"], na_rep="—")
        .format("{:.0f}", subset=["rsi_14"], na_rep="—")
    )


def _chart(asset_key: str, row: pd.Series) -> None:
    head, frame_col = st.columns([3, 1.4], vertical_alignment="center")
    with head:
        section_title(row["name"] or row["symbol"], row["symbol"])
    timeframe = TIMEFRAMES[frame_col.segmented_control(
        "Timeframe", list(TIMEFRAMES), default="Daily", required=True, key="global_timeframe",
    )]
    history = price_history(
        asset_key, int(row["symbol_id"]), timeframe,
        bars=BARS, indicators=indicator_columns(CHART_OVERLAYS, relative_strength=False),
    )
    if history.empty:
        empty_state(
            f"No {timeframe} prices for {row['symbol']}",
            "Update its price data in System admin, or try another timeframe.",
            "candlestick_chart",
        )
        return
    render_price_chart(history, ChartSpec(
        title=f"{row['symbol']}, {timeframe}",
        timeframe=timeframe,
        overlays=CHART_OVERLAYS,
        volume_studies=asset_key != FOREX,
        line_colors=CHART_COLORS,
    ))


def display_market(label: str, asset_key: str) -> None:
    try:
        frame = global_market_table(asset_key)
    except Exception as exc:
        st.error(f"{label} could not be read. {exc}")
        return
    if frame.empty:
        update = "Run the daily NSE update" if asset_key == NSE_INDEX else "Update Yahoo Finance prices"
        empty_state(
            f"No {label} prices stored yet",
            f"{update} in System admin to load them.",
            "public",
        )
        return

    group = ALL
    groups = sorted(set(frame["group"]) - {""})
    if groups:
        group = st.pills(
            "Country" if asset_key == GLOBAL_INDEX else "Group", [ALL, *groups],
            default=ALL, required=True, key=f"global_group_{asset_key}",
            format_func=lambda name: name.removesuffix(" Index"),
        )
    if group != ALL:
        frame = frame[frame["group"] == group]
    frame = frame.reset_index(drop=True)
    table = _table(frame)

    number = st.column_config.NumberColumn
    with st.container(key="panel_global_table"):
        head, export = st.columns([5, 1], vertical_alignment="center")
        with head:
            section_title(label, "Select a row to see its chart")
        export.download_button(
            "Download CSV", to_csv(table), f"{asset_key}_overview.csv", "text/csv",
            icon=":material/download:", on_click="ignore", width="stretch",
        )
        selection = st.dataframe(
            _style(table),
            hide_index=True,
            height=min(560, 38 + 35 * len(table)),
            column_config={
                "name": st.column_config.TextColumn("Name", pinned=True),
                "symbol": st.column_config.TextColumn("Symbol"),
                "group": st.column_config.TextColumn("Country" if asset_key == GLOBAL_INDEX else "Group"),
                "close": number("Last close"),
                "date": st.column_config.DateColumn("As of", format="DD MMM YYYY"),
                **{column: number(title) for column, title in PERIODS.items()},
                "from_high": number("From 52W high"),
                "rsi_14": number("RSI 14"),
                "sma_50": st.column_config.TextColumn("SMA 50"),
                "sma_200": st.column_config.TextColumn("SMA 200"),
            },
            on_select="rerun",
            selection_mode="single-row",
            key=f"global_table_{asset_key}_{group}",
            alt=f"{label} overview",
        )
    rows = selection.selection.rows
    if not rows or rows[0] >= len(frame):
        return
    with st.container(key="panel_global_chart"):
        try:
            _chart(asset_key, frame.iloc[rows[0]])
        except Exception as exc:
            st.error(f"The chart could not be drawn. {exc}")
