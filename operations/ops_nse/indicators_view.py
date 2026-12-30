"""Indices whose RSI just crossed above its weighted average."""

import pandas as pd
import streamlit as st

from core.components import (
    load_error,
    section_title,
    view_switch,
)
from operations.common.queries import index_crossovers

TIMEFRAMES = {"Daily": "1d", "Weekly": "1wk", "Monthly": "1mo"}
LOW, SPLIT, HIGH = 30, 50, 80


def _panel(title: str, note: str, rows: pd.DataFrame, key: str) -> None:
    with st.container(key=f"panel_{key}"):
        section_title(title, note)
        if rows.empty:
            st.caption("No index crossed in this range on the latest bar.")
            return
        st.dataframe(
            rows,
            hide_index=True,
            column_config={
                "Symbol": st.column_config.TextColumn("Index", pinned=True),
                "Date": st.column_config.DateColumn("Bar", format="DD MMM YYYY"),
                "RSI_9": st.column_config.ProgressColumn(
                    "RSI 9", min_value=0, max_value=100, format="%.2f"
                ),
                "WMA_RSI_9_21": st.column_config.NumberColumn("WMA 21 of RSI", format="%.2f"),
            },
            alt=title,
        )


def display_index_indicators() -> None:
    timeframe = TIMEFRAMES[view_switch("Timeframe", list(TIMEFRAMES), key="nse_rsi_timeframe")]
    try:
        rows = index_crossovers(LOW, HIGH, timeframe=timeframe)
    except Exception as exc:
        load_error("RSI crossovers", exc)
        return
    average = rows["WMA_RSI_9_21"]
    left, right = st.columns(2, gap="medium")
    with left:
        _panel(
            "Breakout", f"RSI crossed up while its average is between {LOW} and {SPLIT}",
            rows[average < SPLIT], "rsi_breakout",
        )
    with right:
        _panel(
            "Momentum", f"RSI crossed up while its average is between {SPLIT} and {HIGH}",
            rows[average > SPLIT], "rsi_momentum",
        )
