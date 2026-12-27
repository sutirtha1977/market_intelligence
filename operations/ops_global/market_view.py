"""One market or index universe: a ranked list beside the selected symbol's chart."""

from html import escape

import pandas as pd
import streamlit as st

from config.db_config import FOREX, GLOBAL_INDEX, NSE_INDEX
from core.components import Stat, empty_state, format_price, signed_tone, stat_strip
from core.tokens import active_palette
from operations.common.market_summary import move, period_switch, tone_class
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
NEAR_HIGH = -2.0  # % from the 52-week high that counts as near it
RSI_HIGH, RSI_LOW = 70, 30
CHART_HEIGHT = 640
LIST_HEIGHT = 640


def _trend(close: pd.Series, average: pd.Series) -> pd.Series:
    side = (close > average).map({True: "Above", False: "Below"})
    return side.where(average.notna())


def _table(frame: pd.DataFrame) -> pd.DataFrame:
    table = frame[["name", "symbol", "group", "close", "date", *PERIODS, "from_high", "rsi_14"]].assign(
        sma_50=_trend(frame["close"], frame["sma_50"]),
        sma_200=_trend(frame["close"], frame["sma_200"]),
    )
    return table if table["group"].any() else table.drop(columns="group")


def _tint(colour: str, share: float) -> str:
    """A translucent fill of a #rrggbb colour."""
    red, green, blue = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return f"background-color:rgba({red},{green},{blue},{share:.2f})"


def _style(table: pd.DataFrame, period: str):
    palette = active_palette()
    largest = table[period].abs().max()

    def signed(value: float) -> str:
        if pd.isna(value) or value == 0:
            return ""
        return f"color:{palette['up' if value > 0 else 'down']}"

    def heat(value: float) -> str:
        """A stronger tint marks a larger move in the chosen period."""
        if pd.isna(value) or value == 0:
            return ""
        return _tint(palette["up" if value > 0 else "down"], 0.06 + 0.2 * abs(value) / largest)

    def trend(side: str) -> str:
        if pd.isna(side):
            return ""
        return f"color:{palette['up' if side == 'Above' else 'down']}"

    return (
        table.style.map(signed, subset=list(PERIODS))
        .map(heat, subset=[period])
        .map(trend, subset=["sma_50", "sma_200"])
        .format(format_price, subset=["close"])
        .format("{:+.2f}%", subset=[*PERIODS, "from_high"], na_rep="—")
        .format("{:.0f}", subset=["rsi_14"], na_rep="—")
    )


def summary_stats(frame: pd.DataFrame, period: str) -> list[Stat]:
    """Breadth of the listed symbols. Each count is out of those that have the figure."""
    change = frame[period].dropna()
    up, down = int((change > 0).sum()), int((change < 0).sum())

    def above(column: str, label: str) -> Stat:
        known = frame.dropna(subset=["close", column])
        count = int((known["close"] > known[column]).sum())
        return Stat(label, f"{count} of {len(known)}" if len(known) else "—")

    high, rsi = frame["from_high"].dropna(), frame["rsi_14"].dropna()
    return [
        Stat(f"Up, {PERIODS[period]}", f"{up} of {len(change)}", f"{down} down"),
        above("sma_50", "Above 50-day average"),
        above("sma_200", "Above 200-day average"),
        Stat("Near 52-week high", str(int((high >= NEAR_HIGH).sum())), f"Within {-NEAR_HIGH:.0f}%"),
        Stat(
            f"RSI above {RSI_HIGH}",
            str(int((rsi > RSI_HIGH).sum())),
            f"{int((rsi < RSI_LOW).sum())} below {RSI_LOW}",
        ),
    ]


def header_html(row: pd.Series) -> str:
    """Name, symbol, last close and the day's move of the selected symbol."""
    change = row["chg_1d"]
    tone = tone_class(None if pd.isna(change) else change).strip()
    return (
        f'<div class="mi-symbol"><b>{escape(str(row["name"] or row["symbol"]))}</b>'
        f'<small>{escape(str(row["symbol"]))}</small>'
        f'<span>{format_price(row["close"])}</span><span class="{tone}">{move(change)}</span>'
        f"<small>{row['date']:%d %b %Y}</small></div>"
    )


def fact_stats(row: pd.Series) -> list[Stat]:
    """The selected symbol's stored figures."""

    def change(label: str, value: float) -> Stat:
        return Stat(label, "—" if pd.isna(value) else move(value),
                    tone=signed_tone(None if pd.isna(value) else value))

    def averages() -> str:
        """Which side of the 50 and 200 day averages the close is on."""
        above = {days: row["close"] > row[f"sma_{days}"] for days in ("50", "200")
                 if pd.notna(row[f"sma_{days}"]) and row[f"sma_{days}"]}
        if not above:
            return "—"
        if len(above) == 2 and len(set(above.values())) == 1:
            return "Above both" if above["50"] else "Below both"
        return ", ".join(f"{'Above' if side else 'Below'} {days}" for days, side in above.items())

    rsi = row["rsi_14"]
    return [
        change("1 week", row["chg_1w"]),
        change("1 month", row["chg_1m"]),
        change("This year", row["chg_ytd"]),
        Stat("From 52-week high",
             "—" if pd.isna(row["from_high"]) else f"{row['from_high']:.1f}%"),
        Stat("RSI 14", "—" if pd.isna(rsi) else f"{rsi:.0f}"),
        Stat("50 and 200 day", averages()),
    ]


def _list(asset_key: str, frame: pd.DataFrame, period: str, state: str) -> pd.Series:
    """The ranked list. Returns the selected row; one row is always selected."""
    table = pd.DataFrame({
        "name": frame["name"].fillna(frame["symbol"]),
        "close": frame["close"],
        period: frame[period],
    })

    def signed(value: float) -> str:
        if pd.isna(value) or value == 0:
            return ""
        return f"color:{active_palette()['up' if value > 0 else 'down']};font-weight:600"

    key = f"global_list_{state}"
    # A new order or list keeps the symbol being viewed, wherever it has moved to.
    saved = f"global_default_{asset_key}"
    if st.session_state.get(saved, ("", 0))[0] != key:
        symbols = frame["symbol_id"].tolist()
        viewing = st.session_state.get(f"global_symbol_{asset_key}")
        st.session_state[saved] = (key, symbols.index(viewing) if viewing in symbols else 0)
    selection = st.dataframe(
        table.style.map(signed, subset=[period])
        .format(format_price, subset=["close"])
        .format("{:+.2f}%", subset=[period], na_rep="—"),
        hide_index=True,
        height=min(LIST_HEIGHT, 38 + 35 * len(table)),
        row_height=35,
        column_config={
            "name": st.column_config.TextColumn("Name", width=200),
            "close": st.column_config.NumberColumn("Last", width=82),
            period: st.column_config.NumberColumn(PERIODS[period], width=72),
        },
        on_select="rerun",
        selection_mode="single-row-required",
        selection_default={"selection": {"rows": [st.session_state[saved][1]]}},
        key=key,
        alt="Symbols ranked by change",
    )
    rows = selection.selection.rows
    row = frame.iloc[rows[0] if rows and rows[0] < len(frame) else 0]
    st.session_state[f"global_symbol_{asset_key}"] = row["symbol_id"]
    return row


def show_chart(asset_key: str, row: pd.Series) -> None:
    timeframe = TIMEFRAMES[st.segmented_control(
        "Timeframe", list(TIMEFRAMES), default="Daily", required=True, key="global_timeframe",
        label_visibility="collapsed",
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
        zoom_controls=True,
    ), height=CHART_HEIGHT)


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
    listing, detail = st.columns([1.3, 2.5], gap="medium")
    with listing, st.container(key="panel_global_list"):
        search = st.text_input(
            "Find", placeholder="Find name or symbol", key=f"global_search_{asset_key}",
            label_visibility="collapsed",
        ).strip()
        period = period_switch(f"global_period_{asset_key}")
        if groups:
            group = st.pills(
                "Country" if asset_key == GLOBAL_INDEX else "Group", [ALL, *groups],
                default=ALL, required=True, key=f"global_group_{asset_key}",
                format_func=lambda name: name.removesuffix(" Index"),
            )
        if group != ALL:
            frame = frame[frame["group"] == group]
        if search:
            found = frame[["name", "symbol"]].apply(
                lambda column: column.str.contains(search, case=False, regex=False, na=False)
            )
            frame = frame[found.any(axis=1)]
        if frame.empty:
            empty_state("Nothing matches", "Change the search or the filter above.", "search")
            return
        frame = frame.sort_values(period, ascending=False, na_position="last").reset_index(drop=True)
        st.caption(f"{len(frame)} listed, strongest first")
        row = _list(asset_key, frame, period, f"{asset_key}_{group}_{period}_{search}")

    with detail:
        st.html(header_html(row))
        with st.container(key="market_facts"):
            stat_strip(fact_stats(row))
        with st.container(key="panel_global_chart"):
            try:
                show_chart(asset_key, row)
            except Exception as exc:
                st.error(f"The chart could not be drawn. {exc}")

    with st.expander(f"All columns, breadth and CSV download for {label}"):
        stat_strip(summary_stats(frame, period))
        table = _table(frame)
        st.download_button(
            "Download CSV", to_csv(table), f"{asset_key}_overview.csv", "text/csv",
            icon=":material/download:", on_click="ignore",
        )
        number = st.column_config.NumberColumn
        st.dataframe(
            _style(table, period),
            hide_index=True,
            column_config={
                "name": st.column_config.TextColumn("Name", pinned=True, width="medium"),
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
            alt=f"{label} overview",
        )
