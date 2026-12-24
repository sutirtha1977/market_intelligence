"""Index breadth: every NSE index placed by its SRT (close / 124-day average)."""

import re
import statistics
from datetime import date
from html import escape
from typing import Any

import streamlit as st

from core.components import Stat, empty_state, section_title, stat_strip
from operations.common.queries import market_snapshot

NEUTRAL = 1.00
FULL_SCALE = 0.12  # distance from neutral at which a tile reaches full tint
RANKED = 5

SEGMENT_ORDER = (
    "Derivative Index",
    "Broad Market Index",
    "Sectoral Index",
    "Thematic Index",
    "Strategy Index",
)


def clean_rows(rows: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Keep named rows with an SRT and flag the ones behind the latest date."""
    kept = [
        {
            "name": str(row["index_name"]).strip(),
            "segment": str(row["index_segment"] or "Other").strip(),
            "srt": round(float(row["srt"]), 2),
            "date": row["date"],
        }
        for row in rows or []
        if row["index_name"] and row["srt"] is not None
    ]
    latest = max((row["date"] for row in kept), default=None)
    for row in kept:
        row["stale"] = row["date"] < latest
    return kept


def direction(srt: float) -> str:
    """up, down or flat relative to 1.00."""
    if srt == NEUTRAL:
        return "flat"
    return "up" if srt > NEUTRAL else "down"


def _short(name: str, segment: str) -> str:
    """Drop the repeated "Nifty" where the segment makes it obvious."""
    if segment in SEGMENT_ORDER[:2]:
        return name
    return re.sub(r"^Nifty\s*", "", name) or name


def _segment_rank(segment: str) -> tuple[int, str]:
    order = SEGMENT_ORDER.index(segment) if segment in SEGMENT_ORDER else len(SEGMENT_ORDER)
    return order, segment


def _tip(row: dict[str, Any]) -> str:
    return escape(f"{row['name']}: SRT {row['srt']:.2f} on {row['date']:%d %b %Y}", quote=True)


def _tape_html(fresh: list[dict[str, Any]]) -> str:
    """One tick per index on a shared SRT axis centred on 1.00."""
    reach = max(max(abs(row["srt"] - NEUTRAL) for row in fresh) * 1.08, 0.05)
    ticks = "".join(
        f'<span class="tick {direction(row["srt"])}" '
        f'style="left:{50 + (row["srt"] - NEUTRAL) / reach * 50:.2f}%" '
        f'title="{_tip(row)}"></span>'
        for row in fresh
    )
    axis = "".join(
        f'<span class="axis" style="left:{50 + share * 50}%">'
        f"{NEUTRAL + share * reach:.2f}</span>"
        for share in (-0.92, -0.5, 0, 0.5, 0.92)
    )
    return (
        '<div class="mi-tape" role="img" aria-label="Distribution of index SRT values">'
        '<span class="zone" style="width:50%"></span>'
        '<span class="zone up" style="left:50%;right:0"></span>'
        f'{ticks}<span class="mid"></span>{axis}'
        '<span class="tag edge" style="left:0">Below 124-day average</span>'
        '<span class="tag edge" style="right:0">Above 124-day average</span></div>'
    )


def _ranks_html(fresh: list[dict[str, Any]]) -> str:
    ranked = sorted(fresh, key=lambda row: row["srt"], reverse=True)

    def block(title: str, rows: list[dict[str, Any]]) -> str:
        items = "".join(
            f'<div class="row"><span>{escape(row["name"])}</span>'
            f'<b class="mi-{direction(row["srt"])}">{row["srt"]:.2f}</b></div>'
            for row in rows
        )
        return f"<div><h3>{title}</h3>{items}</div>"

    return (
        '<div class="mi-ranks">'
        + block("Strongest", ranked[:RANKED])
        + block("Weakest", ranked[::-1][:RANKED])
        + "</div>"
    )


def _tile_html(row: dict[str, Any]) -> str:
    name = escape(_short(row["name"], row["segment"]))
    body = f'<span class="name">{name}</span><b>{row["srt"]:.2f}</b>'
    if row["stale"]:
        return f'<div class="mi-tile stale" title="{_tip(row)}">{body}</div>'
    side = direction(row["srt"])
    style = ""
    if side != "flat":
        strength = min(abs(row["srt"] - NEUTRAL) / FULL_SCALE, 1.0)
        style = (
            f' style="background:color-mix(in srgb, var(--mi-{side}) '
            f'{8 + 22 * strength:.0f}%, var(--mi-surface))"'
        )
    return f'<div class="mi-tile"{style} title="{_tip(row)}">{body}</div>'


def _segments_html(rows: list[dict[str, Any]]) -> str:
    blocks = []
    for segment in sorted({row["segment"] for row in rows}, key=_segment_rank):
        members = sorted(
            (row for row in rows if row["segment"] == segment),
            key=lambda row: (row["stale"], -row["srt"]),
        )
        title = escape(re.sub(r"\s+Index$", "", segment))
        blocks.append(
            f'<div class="mi-segment"><h3>{title} <span>{len(members)}</span></h3>'
            f'<div class="mi-tiles">{"".join(map(_tile_html, members))}</div></div>'
        )
    return "".join(blocks)


def render_breadth() -> None:
    """Breadth tape, counts, leaders and laggards, then every index by segment."""
    try:
        rows = clean_rows(market_snapshot()["index_srt"])
    except Exception:
        rows = []
    if not rows:
        section_title("Index breadth")
        empty_state(
            "No index SRT stored yet",
            "Run the daily NSE update in System admin to calculate it.",
            "stacked_line_chart",
        )
        return

    fresh = [row for row in rows if not row["stale"]]
    values = [row["srt"] for row in fresh]
    sides = [direction(value) for value in values]
    latest: date = max(row["date"] for row in rows)

    section_title(
        "Index breadth",
        f"SRT is the close divided by its 124-day average, as of {latest:%d %b %Y}",
    )
    st.html(_tape_html(fresh))
    stat_strip([
        Stat("Above 1.00", str(sides.count("up")), f"of {len(fresh)} indices", tone="up"),
        Stat("Below 1.00", str(sides.count("down")), f"of {len(fresh)} indices", tone="down"),
        Stat("At 1.00", str(sides.count("flat"))),
        Stat("Median SRT", f"{statistics.median(values):.2f}"),
    ])
    st.html(_ranks_html(fresh))
    st.html(_segments_html(rows))

    stale = [row for row in rows if row["stale"]]
    if stale:
        names = ", ".join(f"{row['name']} ({row['date']:%d %b %Y})" for row in stale)
        st.caption(f"Outdated and left out of the figures above: {names}.")
