"""The Pulse layout shared by the market overviews: headline figures and colour tiles."""

from html import escape
from urllib.parse import quote

import pandas as pd
import streamlit as st

from config.logger import log
from core.components import format_price, section_title, signed_tone
from operations.common.queries import price_history
from services.market.global_market_service import PERIODS, current_rows


def tone_class(value: float | None) -> str:
    """The stylesheet class for a rise or a fall."""
    tone = signed_tone(value)
    return f" mi-{tone}" if tone else ""


def sparkline(history: list[float]) -> str:
    """Trend line as a CSS mask, because st.html strips inline SVG."""
    if len(history) < 2:
        return ""
    low, high = min(history), max(history)
    step = 72 / (len(history) - 1)
    points = " ".join(
        f"{i * step:.1f},{28 - (value - low) / ((high - low) or 1) * 26:.1f}"
        for i, value in enumerate(history)
    )
    image = quote(
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 72 30'>"
        f"<polyline points='{points}' fill='none' stroke='black' stroke-width='1.5'/></svg>"
    )
    return (
        f'<span class="spark{tone_class(history[-1] - history[0])}" role="img" '
        f'aria-label="Last {len(history)} daily closes" '
        f'style="-webkit-mask-image:url(data:image/svg+xml,{image});'
        f'mask-image:url(data:image/svg+xml,{image})"></span>'
    )


def period_switch(key: str) -> str:
    return st.segmented_control(
        "Change period", list(PERIODS), default="chg_1d", required=True,
        format_func=PERIODS.get, key=key,
    )


SPARK_BARS = 30
SPANS = {"chg_1d": "on the day", "chg_1w": "over a week", "chg_1m": "over a month",
         "chg_ytd": "this year"}


def move(value: float | None) -> str:
    """Arrow and percentage, so direction never depends on colour alone."""
    if value is None or pd.isna(value):
        return "—"
    arrow = "▲ " if value > 0 else "▼ " if value < 0 else ""
    return f"{arrow}{value:+.2f}%"


def _history(asset_key: str, symbol_id: int) -> list[float]:
    """Recent closes for a trend line. A failure only leaves the line out."""
    try:
        frame = price_history(asset_key, symbol_id, "1d", bars=SPARK_BARS)
        return frame["close"].dropna().tolist()
    except Exception as exc:
        log(f"Trend line could not be read: {exc}", "warning")
        return []


def headline_card(
    label: str, asset_key: str, frame: pd.DataFrame, symbol: str, *, toned: bool = True
) -> str:
    """One headline figure. `toned=False` where a rise is not good news."""
    match = frame[frame["symbol"].str.upper() == symbol.upper()] if not frame.empty else frame
    if match.empty:
        return (f'<div class="card"><span>{escape(label)}</span><b>—</b>'
                "<small>No prices stored</small></div>")
    row = match.iloc[0]
    change = row["chg_1d"]
    tone = tone_class(None if pd.isna(change) else change).strip() if toned else ""
    line = sparkline(_history(asset_key, int(row["symbol_id"])))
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
