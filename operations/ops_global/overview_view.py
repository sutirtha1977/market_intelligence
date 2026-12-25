"""Headline prices and the biggest movers in each global market."""

import pandas as pd
import streamlit as st

from config.db_config import COMMODITY, CRYPTO, FOREX, GLOBAL_INDEX
from core.components import Stat, empty_state, format_price, section_title, signed_tone, stat_strip
from operations.common.queries import global_market_table
from services.market.global_market_service import MARKETS, PERIODS, movers

# Label, market, symbol.
HEADLINES = (
    ("S&P 500", GLOBAL_INDEX, "^GSPC"),
    ("Nasdaq 100", GLOBAL_INDEX, "^NDX"),
    ("Gold", COMMODITY, "GC=F"),
    ("Crude oil WTI", COMMODITY, "CL=F"),
    ("USD/INR", FOREX, "USDINR=X"),
    ("Bitcoin", CRYPTO, "BTC-USD"),
)


def _headline(label: str, frame: pd.DataFrame, symbol: str) -> Stat:
    match = frame[frame["symbol"] == symbol]
    if match.empty:
        return Stat(label, "—", "No prices stored")
    row = match.iloc[0]
    change = row["chg_1d"]
    moved = f"{change:+.2f}% on " if pd.notna(change) else ""
    return Stat(
        label,
        format_price(row["close"]),
        f"{moved}{row['date']:%d %b}",
        note_tone=signed_tone(change),
    )


def _ranking(title: str, rows: pd.DataFrame, period: str) -> None:
    st.caption(title)
    if rows.empty:
        st.caption("None in this period.")
        return
    st.dataframe(
        rows[["name", period]],
        hide_index=True,
        column_config={
            "name": st.column_config.TextColumn("Name"),
            period: st.column_config.NumberColumn(PERIODS[period], format="%+.2f%%", width="small"),
        },
        alt=title,
    )


def display_global_overview() -> None:
    try:
        frames = {key: global_market_table(key) for key in MARKETS.values()}
    except Exception as exc:
        st.error(f"Global market data could not be read. {exc}")
        return
    if all(frame.empty for frame in frames.values()):
        empty_state(
            "No global market prices stored yet",
            "Update Yahoo Finance prices in System admin to load them.",
            "public",
        )
        return
    stat_strip([_headline(label, frames[key], symbol) for label, key, symbol in HEADLINES])
    period = st.segmented_control(
        "Change period", list(PERIODS), default="chg_1d", required=True,
        format_func=PERIODS.get, key="global_period",
    )
    columns = st.columns(2, gap="medium")
    for position, (label, key) in enumerate(MARKETS.items()):
        with columns[position % 2], st.container(key=f"panel_global_{key}"):
            frame = frames[key]
            if frame.empty:
                section_title(label)
                st.caption("No prices stored.")
                continue
            section_title(label, f"Prices to {frame['date'].max():%d %b %Y}")
            gainers, losers = movers(frame, period)
            up, down = st.columns(2)
            with up:
                _ranking(f"{label}: up", gainers, period)
            with down:
                _ranking(f"{label}: down", losers, period)
