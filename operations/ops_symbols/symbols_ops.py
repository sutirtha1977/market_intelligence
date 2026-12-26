"""Symbol directory with company profile and price history."""

from html import escape
from typing import Any

import pandas as pd
import streamlit as st

from config.db_config import ASSET_CHOICE_MAP
from core.components import (
    display_decimals,
    empty_state,
    format_price,
    section_title,
    signed_tone,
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


def _directory(asset_key: str, filters: dict[str, Any]) -> tuple[int | None, int | None]:
    """Directory table and pager. Returns (selected symbol_id, first symbol_id shown)."""
    signature = (asset_key, *filters.values())
    if st.session_state.get("symbols_signature") != signature:
        st.session_state.symbols_signature = signature
        st.session_state.symbols_page = 1
    result = symbol_page(asset_key, page=st.session_state.symbols_page, **filters)

    section_title("Directory", f"{result['total_records']:,} symbols")
    if not result["records"]:
        empty_state("No symbols match", "Clear a filter or try a shorter search.")
        return None, None
    page, pages = result["page"], result["total_pages"]
    selection = st.dataframe(
        pd.DataFrame(result["records"]),
        hide_index=True,
        height=min(720, 40 * len(result["records"]) + 43),
        row_height=40,
        column_order=["symbol", "name", "marketCap"],
        column_config={
            "symbol": st.column_config.TextColumn("Symbol", pinned=True, width=100),
            "name": st.column_config.TextColumn("Company", width=170),
            "marketCap": st.column_config.NumberColumn("Market cap", format="compact", width=80),
        },
        on_select="rerun",
        selection_mode="single-row",
        key=f"symbols_table_{hash(signature)}_{page}",
        alt="Symbol directory",
    )
    with st.container(horizontal=True, horizontal_alignment="distribute",
                      vertical_alignment="center"):
        st.button(
            "Previous", icon=":material/chevron_left:", disabled=page <= 1,
            on_click=_turn_page, args=(-1,), key="symbols_previous",
        )
        st.caption(f"Page {page} of {pages}", width="content")
        st.button(
            "Next", icon=":material/chevron_right:", icon_position="right",
            disabled=page >= pages, on_click=_turn_page, args=(1,), key="symbols_next",
        )
    rows = selection.selection.rows
    first = result["records"][0]["symbol_id"]
    return (result["records"][rows[0]]["symbol_id"] if rows else None), first


# ---------------------------------------------------------------- detail

# label, trading days back
PERIODS = (("1 week", 5), ("1 month", 21), ("3 months", 63), ("6 months", 126), ("1 year", 252))
KEY_FIGURES = (
    ("Market cap", "marketCap"), ("Trailing P/E", "trailingPE"), ("Price / book", "priceToBook"),
    ("Return on equity", "returnOnEquity"), ("Debt / equity", "debtToEquity"), ("Beta", "beta"),
)


def period_returns(closes: pd.Series) -> list[tuple[str, float | None]]:
    """Percentage change over each period, or None where history is too short."""
    returns = []
    for label, back in PERIODS:
        then = closes.iloc[-1 - back] if len(closes) > back else None
        change = (closes.iloc[-1] / then - 1) * 100 if then and pd.notna(then) else None
        returns.append((label, None if change is None or pd.isna(change) else float(change)))
    return returns


def year_range(details: dict[str, Any], history: pd.DataFrame) -> tuple[float, float] | None:
    """52-week low and high: from the company profile, else from a year of stored bars."""
    low, high = details.get("fiftyTwoWeekLow"), details.get("fiftyTwoWeekHigh")
    if is_missing(low) or is_missing(high):
        if len(history) < 240:
            return None
        year = history.tail(252)
        low, high = year["low"].min(), year["high"].max()
    low, high = float(low), float(high)
    if history.empty:
        return low, high
    # A stored profile can be older than the prices, so today's close may lie outside it.
    last = float(history["close"].iloc[-1])
    return min(low, last), max(high, last)


def _tone_class(value: float | None) -> str:
    tone = signed_tone(value)
    return f" mi-{tone}" if tone else ""


def _hero(details: dict[str, Any], history: pd.DataFrame) -> str:
    symbol = str(details["symbol"] or "?")
    chips = [details.get("exchange"), details.get("sector"), details.get("industry")]
    tags = "".join(f"<em>{escape(str(c))}</em>" for c in chips if not is_missing(c))
    tags += f'<em class="{"on" if details["is_active"] else ""}">' \
            f'{"Active" if details["is_active"] else "Inactive"}</em>'
    if details["is_future"]:
        tags += '<em class="fut">Futures</em>'

    price = ""
    if not history.empty:
        closes = history["close"]
        decimals = display_decimals(history[["high", "low", "close"]].tail(60).to_numpy().ravel())
        change = None
        if len(closes) > 1 and closes.iloc[-2]:
            change = float((closes.iloc[-1] / closes.iloc[-2] - 1) * 100)
        moved = "" if change is None else (
            f'<span class="move{_tone_class(change)}">{change:+.2f}%</span>'
        )
        price = (
            f'<div class="price"><b>{escape(format_price(closes.iloc[-1], decimals))}</b>{moved}'
            f'<small>Close on {history["date"].iloc[-1]:%d %b %Y}</small></div>'
        )

    span = year_range(details, history)
    ranged = ""
    if span and not history.empty and span[1] > span[0]:
        low, high = span
        last = float(history["close"].iloc[-1])
        at = (last - low) / (high - low) * 100
        decimals = display_decimals([low, high, last])
        ranged = (
            f'<div class="range"><div class="ends"><span>52-week low<b>'
            f"{escape(format_price(low, decimals))}</b></span><span>{(last / high - 1) * 100:+.1f}% "
            f"from high</span><span>52-week high<b>{escape(format_price(high, decimals))}</b></span>"
            f'</div><div class="track"><i style="left:{at:.1f}%"></i></div></div>'
        )

    returns = ""
    if not history.empty:
        cells = "".join(
            f'<div><span>{label}</span><b class="{_tone_class(value).strip()}">'
            f'{"—" if value is None else f"{value:+.1f}%"}</b></div>'
            for label, value in period_returns(history["close"])
        )
        returns = f'<div class="returns">{cells}</div>'

    figures = [(label, column) for label, column in KEY_FIGURES if not is_missing(details.get(column))]
    facts = "".join(
        f"<div><span>{label}</span><b>{escape(format_field(column, details[column]))}</b></div>"
        for label, column in figures
    )
    facts = f'<div class="figures">{facts}</div>' if facts else ""

    return (
        f'<div class="mi-stock"><div class="top"><span class="mark">{escape(symbol[:2])}</span>'
        f'<div class="who"><h2>{escape(symbol)}</h2><p>{escape(str(details["name"] or ""))}</p>'
        f'<div class="tags">{tags}</div></div>{price}</div>{ranged}{returns}{facts}</div>'
    )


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
    render_price_chart(history, ChartSpec(
        title=f"{details['symbol']}, {timeframe}", timeframe=timeframe, overlays=CHART_OVERLAYS,
    ), height=600)


def _detail(asset_key: str, symbol_id: int) -> None:
    details = symbol_details(asset_key, symbol_id)
    if not details:
        empty_state("Symbol not found", "It may have been removed. Select another row.")
        return
    history = price_history(asset_key, symbol_id, "1d", bars=260)
    with st.container(key="panel_symbol_hero"):
        st.html(_hero(details, history))
    with st.container(key="panel_symbol_detail"):
        price, profile = st.tabs(
            ["Price and indicators", "Company profile"], key="symbols_view", on_change="rerun"
        )
        if price.open:
            with price:
                _price(asset_key, details)
        if profile.open:
            with profile:
                _profile(details)


# ---------------------------------------------------------------- page

def _counts(overview: dict[str, Any]) -> str:
    """The size of the chosen market in one line."""
    parts = (("symbols", "total"), ("active", "active"), ("inactive", "inactive"),
             ("with company profile", "with_info"))
    spans = "".join(f"<span><b>{overview[key]:,}</b> {label}</span>" for label, key in parts)
    return f'<div class="mi-counts">{spans}</div>'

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
        st.html(_counts(overview))

    directory_col, detail_col = st.columns([4, 7], gap="medium")
    with directory_col, st.container(key="panel_directory"):
        try:
            picked, first = _directory(asset_key, filters)
        except Exception as exc:
            st.error(f"The directory could not be read. {exc}")
            return
    # The last selection stays open while paging or filtering the same market.
    if picked is not None:
        st.session_state.symbols_selected = (asset_key, picked)
    selected = st.session_state.get("symbols_selected")
    # Until a row is picked, the first one is open.
    shown = selected[1] if selected and selected[0] == asset_key else first
    with detail_col:
        if shown is None:
            empty_state("No symbol to show", "Clear a filter or try a shorter search.",
                        "candlestick_chart")
            return
        try:
            _detail(asset_key, shown)
        except Exception as exc:
            st.error(f"This symbol could not be read. {exc}")
