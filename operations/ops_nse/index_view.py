"""Index overview: price, SRT position and distance from highs."""

import pandas as pd
import streamlit as st

from core.components import Stat, empty_state, section_title, stat_strip
from core.tokens import active_palette
from operations.common.queries import index_overview, to_csv

ALL = "All"
GROUP_ORDER = ["Derivative Index", "Sectoral Index", "Broad Market Index"]

# SRT bands used by the table colours.
SRT_LOW, SRT_HIGH = 0.9, 1.2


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


def _style(frame: pd.DataFrame):
    palette = active_palette()

    def srt(value: float) -> str:
        if pd.isna(value):
            return ""
        tone = "up" if value < SRT_LOW else "down" if value >= SRT_HIGH else "warn"
        return f"color:{palette[tone]};font-weight:600"

    def distance(value: float) -> str:
        if pd.isna(value):
            return ""
        tone = "up" if value > -2 else "warn" if value > -8 else "down"
        return f"color:{palette[tone]}"

    return frame.style.map(srt, subset=["SRT"]).map(
        distance, subset=["% from ATH", "% from 52W high"]
    )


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
    group = st.segmented_control(
        "Index group", [ALL, *groups], default=ALL, required=True,
        format_func=_group_label, key="nse_group",
    )
    if group != ALL:
        frame = frame[frame["Type"] == group]

    near_high = int((frame["% from 52W high"] > -2).sum())
    stat_strip([
        Stat("Indices", str(len(frame)), f"as of {pd.Timestamp(frame['Date'].iloc[0]):%d %b %Y}"),
        Stat("Median SRT", f"{frame['SRT'].median():.2f}" if frame["SRT"].notna().any() else "—"),
        Stat(f"SRT below {SRT_LOW:.2f}", str(int((frame["SRT"] < SRT_LOW).sum()))),
        Stat("Within 2% of 52-week high", str(near_high)),
    ])

    columns = [
        "Symbol", "Type", "Close", "SRT", "SRT range", "Min SRT", "Max SRT",
        "% from ATH", "% from 52W high",
    ]
    table = frame[columns].assign(Type=frame["Type"].map(_group_label))
    number = st.column_config.NumberColumn
    with st.container(key="panel_indices"):
        head, export = st.columns([5, 1], vertical_alignment="center")
        with head:
            section_title(
                "Index table",
                f"SRT is green below {SRT_LOW:.2f}, amber up to {SRT_HIGH:.2f} and red above",
            )
        export.download_button(
            "Download CSV", to_csv(table), "nse_index_overview.csv", "text/csv",
            icon=":material/download:", on_click="ignore", width="stretch",
        )
        st.dataframe(
            _style(table),
            hide_index=True,
            height=min(640, 38 + 35 * len(table)),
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
