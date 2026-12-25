"""Headline cards and gainer/loser panels shared by the market overview tabs."""

import pandas as pd
import streamlit as st

from core.components import Stat, format_price, section_title, signed_tone
from services.market.global_market_service import PERIODS, movers


def headline(label: str, frame: pd.DataFrame, symbol: str, *, toned: bool = True) -> Stat:
    """Latest close of one symbol. `toned=False` where a rise is not good news."""
    match = frame[frame["symbol"].str.upper() == symbol.upper()]
    if match.empty:
        return Stat(label, "—", "No prices stored")
    row = match.iloc[0]
    change = row["chg_1d"]
    moved = f"{change:+.2f}% on " if pd.notna(change) else ""
    return Stat(
        label,
        format_price(row["close"]),
        f"{moved}{row['date']:%d %b}",
        note_tone=signed_tone(change) if toned else "",
    )


def period_switch(key: str) -> str:
    return st.segmented_control(
        "Change period", list(PERIODS), default="chg_1d", required=True,
        format_func=PERIODS.get, key=key,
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


def mover_panels(markets: dict[str, pd.DataFrame], period: str, key: str) -> None:
    """A two-column grid with the best and worst movers of each market."""
    columns = st.columns(2, gap="medium")
    for position, (label, frame) in enumerate(markets.items()):
        with columns[position % 2], st.container(key=f"panel_{key}_{position}"):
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
