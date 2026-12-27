"""SRT: indices ranked beside the selected index's SRT and price, compared over time."""

from html import escape

import pandas as pd
import streamlit as st

from config.db_config import NSE_INDEX
from core.components import Stat, empty_state, format_price, section_title, stat_strip
from core.tokens import active_palette
from operations.common.compare_chart import render_compare_chart
from operations.common.queries import (
    index_overview,
    index_srt_history,
    price_history,
    to_csv,
)

ALL = "All"
GROUP_ORDER = ["Derivative Index", "Sectoral Index", "Broad Market Index"]

# SRT bands used by the table colours.
SRT_LOW, SRT_HIGH = 0.9, 1.2
# Label -> (column, ascending).
ORDERS = {
    "Lowest SRT": ("SRT", True),
    "Highest SRT": ("SRT", False),
    "Nearest high": ("% from 52W high", False),
}
LIST_HEIGHT = 640
SPANS = {"1Y": 365, "3Y": 3 * 365, "All": None}


def add_distances(frame: pd.DataFrame) -> pd.DataFrame:
    """Add % from all-time high, % from 52-week high and SRT range position."""
    out = frame.copy()
    close = out["Close"].astype(float)
    for source, target in (("ATH", "% from ATH"), ("52W High", "% from 52W high")):
        reference = out[source].astype(float)
        out[target] = ((close / reference.where(reference > 0) - 1) * 100).round(1)
    span = out["Max SRT"] - out["Min SRT"]
    position = (out["SRT"] - out["Min SRT"]) / span.where(span > 0)
    out["SRT range"] = position.clip(0, 1) * 100
    return out


def _group_label(group: str) -> str:
    return group.removesuffix(" Index")


def srt_tone(value: float) -> str:
    """Palette name for an SRT value: below the low band, between, or above."""
    if pd.isna(value):
        return ""
    return "up" if value < SRT_LOW else "down" if value >= SRT_HIGH else "warn"


def _srt_css(value: float) -> str:
    tone = srt_tone(value)
    return f"color:{active_palette()[tone]};font-weight:600" if tone else ""


def _style(frame: pd.DataFrame):
    palette = active_palette()

    def distance(value: float) -> str:
        if pd.isna(value):
            return ""
        tone = "up" if value > -2 else "warn" if value > -8 else "down"
        return f"color:{palette[tone]}"

    return frame.style.map(_srt_css, subset=["SRT"]).map(
        distance, subset=["% from ATH", "% from 52W high"]
    )


def _number(value: float, text: str) -> str:
    return "—" if pd.isna(value) else text.format(value)


def header_html(row: pd.Series) -> str:
    """Name, group, close and SRT of the selected index."""
    tone = srt_tone(row["SRT"])
    colour = f' style="color:var(--mi-{tone})"' if tone else ""
    return (
        f'<div class="mi-symbol"><b>{escape(str(row["Symbol"]))}</b>'
        f"<small>{escape(_group_label(str(row['Type'])))}</small>"
        f"<span>{'—' if pd.isna(row['Close']) else format_price(float(row['Close']))}</span>"
        f"<span{colour}>SRT {_number(row['SRT'], '{:.2f}')}</span>"
        f"<small>{pd.Timestamp(row['Date']):%d %b %Y}</small></div>"
    )


def _list(frame: pd.DataFrame, state: str) -> pd.Series:
    """The ranked list. Returns the selected row; one row is always selected."""
    key = f"srt_list_{state}"
    # A new order or list keeps the index being viewed, wherever it has moved to.
    if st.session_state.get("srt_default", ("", 0))[0] != key:
        ids = frame["symbol_id"].tolist()
        viewing = st.session_state.get("srt_symbol")
        st.session_state["srt_default"] = (key, ids.index(viewing) if viewing in ids else 0)
    selection = st.dataframe(
        frame[["Symbol", "SRT", "SRT range"]].style.map(_srt_css, subset=["SRT"])
        .format("{:.2f}", subset=["SRT"], na_rep="—"),
        hide_index=True,
        height=min(LIST_HEIGHT, 38 + 35 * len(frame)),
        row_height=35,
        column_config={
            "Symbol": st.column_config.TextColumn("Index", width=170),
            "SRT": st.column_config.NumberColumn(width=60),
            "SRT range": st.column_config.ProgressColumn(
                "In its range", min_value=0, max_value=100, format="%.0f%%", width=110,
            ),
        },
        on_select="rerun",
        selection_mode="single-row-required",
        selection_default={"selection": {"rows": [st.session_state["srt_default"][1]]}},
        key=key,
        alt="Indices by SRT",
    )
    rows = selection.selection.rows
    row = frame.iloc[rows[0] if rows and rows[0] < len(frame) else 0]
    st.session_state["srt_symbol"] = row["symbol_id"]
    return row


def comparison_data(srt: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """SRT and close on the dates that have both, so the two charts line up."""
    return srt.merge(prices[["date", "close"]], on="date", how="inner")


def _comparison(row: pd.Series) -> None:
    title, span = st.columns([3, 1.3], vertical_alignment="center")
    with title:
        section_title("SRT and price", "Same dates on both charts")
    days = SPANS[span.segmented_control(
        "Span", list(SPANS), default="All", required=True, key="srt_span",
        label_visibility="collapsed",
    )]
    srt = index_srt_history(int(row["symbol_id"]))
    prices = price_history(NSE_INDEX, int(row["symbol_id"]), "1d")
    data = comparison_data(srt, prices)
    if data.empty:
        st.caption("No SRT and price history stored for this index.")
        return
    if days:
        data = data[data["date"] >= data["date"].max() - pd.Timedelta(days=days)]
    render_compare_chart(data, row["Symbol"], row["Min SRT"], row["Max SRT"])


def display_index_overview() -> None:
    try:
        frame = index_overview()
    except Exception as exc:
        st.error(f"Index data could not be read. {exc}")
        return
    if frame.empty:
        empty_state(
            "No index prices stored yet",
            "Run the daily NSE update in System admin to load them.",
            "monitoring",
        )
        return
    frame = add_distances(frame)
    groups = [g for g in GROUP_ORDER if g in set(frame["Type"])]
    groups += sorted(set(frame["Type"].dropna()) - set(groups))

    listing, detail = st.columns([1.3, 2.5], gap="medium")
    with listing, st.container(key="panel_srt_list"):
        search = st.text_input(
            "Find", placeholder="Find an index", key="srt_search", label_visibility="collapsed",
        ).strip()
        order = st.segmented_control(
            "Order", list(ORDERS), default="Lowest SRT", required=True, key="srt_order",
        )
        group = st.pills(
            "Index group", [ALL, *groups], default=ALL, required=True,
            format_func=_group_label, key="nse_group",
        )
        if group != ALL:
            frame = frame[frame["Type"] == group]
        if search:
            frame = frame[frame["Symbol"].str.contains(search, case=False, regex=False, na=False)]
        if frame.empty:
            empty_state("Nothing matches", "Change the search or the filter above.", "search")
            return
        column, ascending = ORDERS[order]
        frame = frame.sort_values(column, ascending=ascending, na_position="last")
        frame = frame.reset_index(drop=True)
        st.caption(
            f"{len(frame)} listed. SRT is green below {SRT_LOW:.2f}, "
            f"amber up to {SRT_HIGH:.2f} and red above."
        )
        row = _list(frame, f"{group}_{order}_{search}")

    with detail:
        st.html(header_html(row))
        with st.container(key="panel_srt_history"):
            try:
                _comparison(row)
            except Exception as exc:
                st.error(f"The charts could not be drawn. {exc}")

    with st.expander("All columns, summary and CSV download"):
        stat_strip([
            Stat("Indices", str(len(frame)), f"as of {pd.Timestamp(frame['Date'].iloc[0]):%d %b %Y}"),
            Stat("Median SRT", f"{frame['SRT'].median():.2f}" if frame["SRT"].notna().any() else "—"),
            Stat(f"SRT below {SRT_LOW:.2f}", str(int((frame["SRT"] < SRT_LOW).sum()))),
            Stat(f"SRT {SRT_HIGH:.2f} and above", str(int((frame["SRT"] >= SRT_HIGH).sum()))),
            Stat("Within 2% of 52-week high", str(int((frame["% from 52W high"] > -2).sum()))),
        ])
        columns = [
            "Symbol", "Type", "Close", "SRT", "SRT range", "Min SRT", "Max SRT",
            "% from ATH", "% from 52W high",
        ]
        table = frame[columns].assign(Type=frame["Type"].map(_group_label))
        st.download_button(
            "Download CSV", to_csv(table), "nse_index_overview.csv", "text/csv",
            icon=":material/download:", on_click="ignore",
        )
        number = st.column_config.NumberColumn
        st.dataframe(
            _style(table),
            hide_index=True,
            column_config={
                "Symbol": st.column_config.TextColumn("Index", pinned=True, width="medium"),
                "Type": st.column_config.TextColumn("Group", width="small"),
                "Close": number(format="localized"),
                "SRT": number(format="%.2f"),
                "SRT range": st.column_config.ProgressColumn(
                    "SRT in its range", min_value=0, max_value=100, format="%.0f%%",
                    help="Where today's SRT sits between its stored minimum and maximum.",
                ),
                "Min SRT": number(format="%.2f"),
                "Max SRT": number(format="%.2f"),
                "% from ATH": number(format="%+.1f%%"),
                "% from 52W high": number(format="%+.1f%%"),
            },
            alt="NSE index overview",
        )
