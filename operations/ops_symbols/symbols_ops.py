"""Symbol directory with company profile and price history."""

from html import escape
from typing import Any

import pandas as pd
import streamlit as st

from config.db_config import ASSET_CHOICE_MAP
from core.components import (
    Stat,
    display_decimals,
    empty_state,
    format_price,
    section_title,
    signed_tone,
    stat_strip,
)
from operations.common.price_chart import (
    BOLLINGER,
    VOLUME,
    ChartSpec,
    indicator_columns,
    render_price_chart,
)
from operations.common.queries import (
    directory_overview,
    price_history,
    symbol_details,
    symbol_page,
)
from operations.ops_symbols.profile_format import (
    PERCENT_FIELDS,
    format_field,
    is_missing,
    profile_sections,
)

PAGE_SIZES = [25, 50, 100, 200]
CHART_OVERLAYS = ("SMA 20", BOLLINGER, VOLUME)
ALL = "All"


# ---------------------------------------------------------------- directory

def _filters(asset_key: str, overview: dict[str, Any]) -> dict[str, Any]:
    """Filter bar. Returns the arguments for one directory query."""
    search_col, status_col, exchange_col, sector_col, size_col = st.columns(
        [2.4, 1.5, 1.2, 1.5, 0.9]
    )
    return {
        "search": search_col.text_input(
            "Search", placeholder="Ticker or company name",
            icon=":material/search:", key="symbols_search",
        ),
        "status": status_col.segmented_control(
            "Status", [ALL, "Active", "Inactive"], default=ALL, required=True, key="symbols_status",
        ),
        "exchange": exchange_col.selectbox(
            "Exchange", overview["exchanges"], index=None, placeholder=ALL,
            key=f"symbols_exchange_{asset_key}",
        ),
        "sector": sector_col.selectbox(
            "Sector", overview["sectors"], index=None, placeholder=ALL,
            key=f"symbols_sector_{asset_key}",
        ),
        "page_size": size_col.selectbox("Rows", PAGE_SIZES, index=1, key="symbols_page_size"),
    }


def _turn_page(step: int) -> None:
    st.session_state.symbols_page += step


def _directory(asset_key: str, filters: dict[str, Any]) -> int | None:
    """Directory table and pager. Returns the selected symbol_id."""
    signature = (asset_key, *filters.values())
    if st.session_state.get("symbols_signature") != signature:
        st.session_state.symbols_signature = signature
        st.session_state.symbols_page = 1
    result = symbol_page(asset_key, page=st.session_state.symbols_page, **filters)

    section_title("Directory", f"{result['total_records']:,} symbols")
    if not result["records"]:
        empty_state("No symbols match", "Clear a filter or try a shorter search.")
        return None
    page, pages = result["page"], result["total_pages"]
    selection = st.dataframe(
        pd.DataFrame(result["records"]),
        hide_index=True,
        height=560,
        column_order=["symbol", "name", "sector", "marketCap", "exchange", "is_active", "is_future"],
        column_config={
            "symbol": st.column_config.TextColumn("Symbol", pinned=True, width=120),
            "name": st.column_config.TextColumn("Name", width="medium"),
            "sector": st.column_config.TextColumn("Sector"),
            "marketCap": st.column_config.NumberColumn("Market cap", format="compact", width="small"),
            "exchange": st.column_config.TextColumn("Exchange", width="small"),
            "is_active": st.column_config.CheckboxColumn("Active", width="small"),
            "is_future": st.column_config.CheckboxColumn("Futures", width="small"),
        },
        on_select="rerun",
        selection_mode="single-row",
        key=f"symbols_table_{hash(signature)}_{page}",
        alt="Symbol directory",
    )
    previous_col, label_col, next_col = st.columns(3, vertical_alignment="center")
    previous_col.button(
        "Previous", icon=":material/chevron_left:", disabled=page <= 1,
        on_click=_turn_page, args=(-1,), width="stretch", key="symbols_previous",
    )
    label_col.markdown(f"Page {page} of {pages}", text_alignment="center")
    next_col.button(
        "Next", icon=":material/chevron_right:", icon_position="right", disabled=page >= pages,
        on_click=_turn_page, args=(1,), width="stretch", key="symbols_next",
    )
    rows = selection.selection.rows
    return result["records"][rows[0]]["symbol_id"] if rows else None


# ---------------------------------------------------------------- detail

def _profile(details: dict[str, Any]) -> None:
    def cell(label: str, column: str, text: str) -> str:
        tone = signed_tone(details[column]) if column in PERCENT_FIELDS else ""
        css = f' class="mi-{tone}"' if tone else ""
        return f"<div><dt>{escape(label)}</dt><dd{css}>{escape(text)}</dd></div>"

    blocks = "".join(
        f"<section><h3>{escape(title)}</h3><dl>{''.join(cell(*row) for row in rows)}</dl></section>"
        for title, rows in profile_sections(details)
    )
    st.html(f'<div class="mi-facts">{blocks}</div>')
    if is_missing(details.get("marketCap")) and is_missing(details.get("sector")):
        st.caption(
            "No company profile is stored for this symbol. "
            "Update symbol information in System admin to load it."
        )
    if not is_missing(details.get("longBusinessSummary")):
        with st.expander("Business summary", icon=":material/description:"):
            st.write(details["longBusinessSummary"])


def _price(asset_key: str, details: dict[str, Any]) -> None:
    frame_col, bars_col = st.columns(2)
    timeframe = frame_col.segmented_control(
        "Bar", ["1d", "1wk", "1mo"], default="1d", required=True, key="symbols_timeframe"
    )
    bars = bars_col.segmented_control(
        "History", [90, 180, 365], default=180, required=True,
        format_func=lambda count: f"{count} bars", key="symbols_bars",
    )
    history = price_history(
        asset_key, details["symbol_id"], timeframe, bars=bars,
        indicators=indicator_columns(CHART_OVERLAYS, relative_strength=False),
    )
    if history.empty:
        empty_state(
            "No price history stored", "Try another bar size, or update prices in System admin.",
            "candlestick_chart",
        )
        return
    closes = history["close"]
    change = (closes.iloc[-1] / closes.iloc[-2] - 1) * 100 if len(closes) > 1 and closes.iloc[-2] else None
    decimals = display_decimals(history[["high", "low", "close"]].to_numpy().ravel())
    stat_strip([
        Stat("Last close", format_price(closes.iloc[-1], decimals), f"{history['date'].iloc[-1]:%d %b %Y}"),
        Stat("Change on previous bar", f"{change:+.2f}%" if change is not None else "—",
             tone=signed_tone(change)),
        Stat("High in view", format_price(history["high"].max(), decimals)),
        Stat("Low in view", format_price(history["low"].min(), decimals)),
    ])
    render_price_chart(history, ChartSpec(
        title=f"{details['symbol']}, {timeframe}", timeframe=timeframe, overlays=CHART_OVERLAYS,
    ), height=600)


def _detail(asset_key: str, symbol_id: int) -> None:
    details = symbol_details(asset_key, symbol_id)
    if not details:
        empty_state("Symbol not found", "It may have been removed. Select another row.")
        return
    title_col, badge_col = st.columns([3, 1.2], vertical_alignment="center")
    with title_col:
        section_title(details["symbol"] or "Unnamed symbol", details["name"] or "")
    with badge_col, st.container(horizontal=True, horizontal_alignment="right"):
        active = details["is_active"]
        st.badge("Active" if active else "Inactive", color="green" if active else "gray")
        if details["is_future"]:
            st.badge("Futures", color="orange")
    stat_strip([
        Stat("Market cap", format_field("marketCap", details["marketCap"])),
        Stat("Trailing P/E", format_field("trailingPE", details["trailingPE"])),
        Stat("Beta", format_field("beta", details["beta"])),
        Stat("52-week range", " – ".join(
            format_field(c, details[c]) for c in ("fiftyTwoWeekLow", "fiftyTwoWeekHigh")
        ) if not is_missing(details["fiftyTwoWeekLow"]) else "—"),
    ])
    profile, price = st.tabs(["Profile", "Price and indicators"], key="symbols_view", on_change="rerun")
    if profile.open:
        with profile:
            _profile(details)
    if price.open:
        with price:
            _price(asset_key, details)


# ---------------------------------------------------------------- page

def handle_symbols_operations() -> None:
    with st.container(key="panel_symbol_filters"):
        label = st.pills(
            "Market", list(ASSET_CHOICE_MAP), default=next(iter(ASSET_CHOICE_MAP)),
            required=True, key="symbols_asset",
        )
        asset_key = ASSET_CHOICE_MAP[label]
        try:
            overview = directory_overview(asset_key)
        except Exception as exc:
            st.error(f"Symbols could not be read. {exc}")
            return
        filters = _filters(asset_key, overview)

    total = overview["total"]

    def share(count: int) -> str:
        return f"{count / total * 100:.0f}% of the market" if total else ""

    stat_strip([
        Stat("Symbols", f"{total:,}", f"in {label}"),
        Stat("Active", f"{overview['active']:,}", share(overview["active"])),
        Stat("Inactive", f"{overview['inactive']:,}", share(overview["inactive"])),
        Stat("With company profile", f"{overview['with_info']:,}", share(overview["with_info"])),
    ])

    directory_col, detail_col = st.columns([5, 6], gap="medium")
    with directory_col, st.container(key="panel_directory"):
        try:
            picked = _directory(asset_key, filters)
        except Exception as exc:
            st.error(f"The directory could not be read. {exc}")
            return
    # The last selection stays open while paging or filtering the same market.
    if picked is not None:
        st.session_state.symbols_selected = (asset_key, picked)
    selected = st.session_state.get("symbols_selected")
    with detail_col:
        if not selected or selected[0] != asset_key:
            empty_state(
                "No symbol selected",
                "Select a row to see its profile, valuation and price chart.",
                "candlestick_chart",
            )
            return
        with st.container(key="panel_symbol_detail"):
            try:
                _detail(asset_key, selected[1])
            except Exception as exc:
                st.error(f"This symbol could not be read. {exc}")
