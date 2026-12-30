"""The Pulse layout shared by the market overviews: headline figures and colour tiles."""

from html import escape

import pandas as pd
import streamlit as st

from config.logger import log
from core.components import format_price, move, section_title, sparkline, tone_class
from operations.common.queries import recent_closes
from services.market.global_market_service import PERIODS, current_rows


def period_switch(key: str) -> str:
    return st.segmented_control(
        "Change period", list(PERIODS), default="chg_1d", required=True,
        format_func=PERIODS.get, key=key,
    )


SPARK_BARS = 30
SPANS = {"chg_1d": "on the day", "chg_1w": "over a week", "chg_1m": "over a month",
         "chg_ytd": "this year"}


def trends(asset_key: str, frame: pd.DataFrame, symbols: list[str]) -> dict[str, list[float]]:
    """Recent closes by symbol for the headline cards. A failure only leaves the lines out."""
    if frame.empty:
        return {}
    wanted = {symbol.upper() for symbol in symbols}
    rows = frame[frame["symbol"].str.upper().isin(wanted)]
    try:
        closes = recent_closes(asset_key, tuple(int(i) for i in rows["symbol_id"]), SPARK_BARS)
    except Exception as exc:
        log(f"Trend lines could not be read: {exc}", "warning")
        return {}
    return {
        symbol.upper(): closes.get(int(symbol_id), [])
        for symbol, symbol_id in zip(rows["symbol"], rows["symbol_id"], strict=True)
    }


def headline_card(
    label: str, frame: pd.DataFrame, symbol: str, history: list[float], *, toned: bool = True
) -> str:
    """One headline figure. `toned=False` where a rise is not good news."""
    match = frame[frame["symbol"].str.upper() == symbol.upper()] if not frame.empty else frame
    if match.empty:
        return (f'<div class="card"><span>{escape(label)}</span><b>—</b>'
                "<small>No prices stored</small></div>")
    row = match.iloc[0]
    change = row["chg_1d"]
    tone = tone_class(None if pd.isna(change) else change).strip() if toned else ""
    line = sparkline(history)
    if not toned:
        line = line.replace(" mi-up", "").replace(" mi-down", "")
    return (
        f'<div class="card"><span>{escape(label)}</span><b>{format_price(row["close"])}</b>'
        f'<div class="foot"><div><em class="{tone}">{move(change)}</em>'
        f'<small>{row["date"]:%d %b %Y}</small></div>'
        f"{line}</div></div>"
    )


def ranked(frame: pd.DataFrame, period: str) -> pd.DataFrame:
    """Symbols with a current figure for the period, strongest first."""
    if frame.empty:
        return frame
    return current_rows(frame).dropna(subset=[period]).sort_values(period, ascending=False)


def lead_sentence(rows: pd.DataFrame, period: str) -> str:
    """Who led and who lagged among ranked rows."""
    if len(rows) < 2:
        return ""
    best, worst = rows.iloc[0], rows.iloc[-1]
    first, last = best["name"] or best["symbol"], worst["name"] or worst["symbol"]
    if worst[period] > 0:
        return f"All up {SPANS[period]}; {first} led"
    if best[period] < 0:
        return f"All down {SPANS[period]}; {last} fell most"
    return f"{first} led; {last} lagged {SPANS[period]}"


def tiles_html(rows: pd.DataFrame, period: str) -> str:
    """One tile per symbol. A stronger tint means a larger move in this market."""
    largest = rows[period].abs().max() or 1
    newest = rows["date"].max()
    tiles = ""
    for row in rows.to_dict("records"):
        value = row[period]
        tone = "up" if value > 0 else "down" if value < 0 else "flat"
        share = round(8 + 24 * abs(value) / largest)
        older = f", {row['date']:%d %b}" if row["date"] != newest else ""
        name = escape(str(row["name"] or row["symbol"]))
        tiles += (
            f'<div class="tile {tone}" style="--share:{share}%" title="{name}">'
            f"<span>{name}</span><b>{move(value)}</b>"
            f'<small>{format_price(row["close"])}{older}</small></div>'
        )
    return f'<div class="mi-tiles">{tiles}</div>'


def breadth_html(values: pd.Series) -> str:
    up, down = int((values > 0).sum()), int((values < 0).sum())
    return (
        f'<div class="mi-split"><span>{up} up, {down} down</span>'
        f'<div><i class="up" style="flex:{up}"></i><i class="down" style="flex:{down}"></i></div></div>'
    )


def market_panel(label: str, frame: pd.DataFrame, period: str) -> None:
    """Up and down count, then one tile per symbol, strongest first."""
    rows = ranked(frame, period)
    if rows.empty:
        section_title(label)
        st.caption("No prices stored." if frame.empty else "No current figures for this period.")
        return
    section_title(f"{label}, strongest first", f"Prices to {frame['date'].max():%d %b %Y}")
    st.html(breadth_html(rows[period]) + tiles_html(rows, period))
    left_out = len(frame) - len(rows)
    if left_out:
        st.caption(f"{left_out} without a current figure for this period.")


def pulse_heading(frame: pd.DataFrame, key: str) -> str:
    """Who led and lagged, beside the period switch. Returns the period."""
    with st.container(horizontal=True, horizontal_alignment="distribute",
                      vertical_alignment="center"):
        heading = st.empty()
        period = period_switch(key)
    sentence = lead_sentence(ranked(frame, period), period)
    heading.html(f'<div class="mi-lead">{escape(sentence or f"Change: {PERIODS[period]}")}</div>')
    return period


def card_row(cards: list[str]) -> None:
    st.html(f'<div class="mi-pulse">{"".join(cards)}</div>')
