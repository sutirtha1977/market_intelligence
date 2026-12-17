
# operations/home_dashboard/home_ops/srt_ops.py

# ==========================================================
# INDEX SRT HEATMAP
#
# Modern financial dashboard using core/styles.py theme.
#
# Segment order:
# 1. Derivative Index
# 2. Broad Market Index
# 3. Sectoral Index
# 4. Thematic Index
# 5. Strategy Index
# 6. Other
#
# Features:
# - SRT heatmap
# - Summary statistics
# - Leaders and laggards
# - Freshness detection
# - Responsive segment groups
# ==========================================================

import html
import re
import statistics
from datetime import date
from typing import List

import streamlit as st

from core.styles import (
    COLOR_MAP,
    FONT_FAMILY,
    FONT_SIZE,
    CARD_SHADOW,
    CARD_SHADOW_HOVER,
)

from operations.home_dashboard.home_ops.market_ops import _get_market_data


# ==========================================================
# SETTINGS
# ==========================================================

SRT_NEUTRAL = 1.00
SRT_FULL_SCALE = 0.12

LEADERS_N = 5
WIDE_GROUP_MIN = 17

_SEGMENT_KEYS = (
    "segment",
    "index_segment",
    "index_segments",
)

_SEGMENT_ORDER = [
    "Derivative Index",
    "Broad Market Index",
    "Sectoral Index",
    "Thematic Index",
    "Strategy Index",
]

_OTHER = "Other"

_FULL_NAME_SEGMENTS = (
    "broad",
    "derivative",
)


# ==========================================================
# THEME COLORS
# All colors sourced from core/styles.py
# ==========================================================

def _theme():

    return {
        "font": FONT_FAMILY,
        "font_size": FONT_SIZE,

        "primary": COLOR_MAP["primary"],
        "primary_light": COLOR_MAP["primary-light"],

        "bullish": COLOR_MAP["bullish"],
        "bullish_bg": COLOR_MAP["bullish-bg"],

        "bearish": COLOR_MAP["bearish"],
        "bearish_bg": COLOR_MAP["bearish-bg"],

        "neutral": COLOR_MAP["neutral"],
        "neutral_bg": COLOR_MAP["neutral-bg"],

        "background": COLOR_MAP["app-bg"],
        "surface": COLOR_MAP["bg-card"],
        "surface_alt": COLOR_MAP["bg-surface"],

        "text": COLOR_MAP["text-primary"],
        "text_secondary": COLOR_MAP["text-secondary"],
        "text_muted": COLOR_MAP["text-muted"],

        "border": COLOR_MAP["card-border"],
        "border_muted": COLOR_MAP["border-muted"],

        "shadow": CARD_SHADOW,
        "shadow_hover": CARD_SHADOW_HOVER,
    }


# ==========================================================
# CSS STYLING
# ==========================================================


def _render_srt_styles():

    c = _theme()

    st.markdown(
        f"""
        <style>

        /* ==========================================
           SRT DASHBOARD - COMPACT DESIGN
        ========================================== */

        .srt-dashboard {{
            width: 100%;
            font-family: {c["font"]};
            font-size: {c["font_size"]};
            color: {c["text"]};
        }}

        .srt-dashboard .srt-card {{
            width: 100%;
            padding: 13px 15px;
            background: {c["surface"]};
            border: 1px solid {c["border"]};
            border-radius: 11px;
            box-shadow: {c["shadow"]};
            transition: box-shadow 0.2s ease;
        }}

        .srt-dashboard .srt-card:hover {{
            box-shadow: {c["shadow_hover"]};
        }}

        /* HEADER */

        .srt-dashboard .srt-head {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 8px;
            padding-bottom: 10px;
            border-bottom: 1px solid {c["border"]};
        }}

        .srt-dashboard .srt-heading {{
            display: flex;
            align-items: center;
            gap: 8px;
        }}

        .srt-dashboard .srt-heading-mark {{
            width: 3px;
            height: 20px;
            border-radius: 4px;
            background: {c["primary"]};
        }}

        .srt-dashboard .srt-title {{
            font-size: 16px;
            font-weight: 750;
            letter-spacing: -0.3px;
            color: {c["text"]};
        }}

        .srt-dashboard .srt-title .sub {{
            display: block;
            margin-top: 2px;
            font-size: 9px;
            font-weight: 500;
            letter-spacing: 0;
            color: {c["text_muted"]};
        }}

        /* SUMMARY KPI */

        .srt-dashboard .srt-summary {{
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 7px;
            margin-top: 11px;
        }}

        .srt-dashboard .srt-stat {{
            min-width: 0;
            padding: 8px 10px;
            background: {c["surface_alt"]};
            border: 1px solid {c["border"]};
            border-radius: 8px;
        }}

        .srt-dashboard .srt-stat-label {{
            font-size: 9px;
            font-weight: 600;
            color: {c["text_secondary"]};
            margin-bottom: 4px;
        }}

        .srt-dashboard .srt-stat-value {{
            font-size: 17px;
            font-weight: 800;
            line-height: 1.15;
            font-variant-numeric: tabular-nums;
            color: {c["text"]};
        }}

        .srt-dashboard .srt-stat.up {{
            background: {c["bullish_bg"]};
            border-color: {c["bullish_bg"]};
        }}

        .srt-dashboard .srt-stat.up .srt-stat-value {{
            color: {c["bullish"]};
        }}

        .srt-dashboard .srt-stat.down {{
            background: {c["bearish_bg"]};
            border-color: {c["bearish_bg"]};
        }}

        .srt-dashboard .srt-stat.down .srt-stat-value {{
            color: {c["bearish"]};
        }}

        .srt-dashboard .srt-stat.flat {{
            background: {c["neutral_bg"]};
            border-color: {c["neutral_bg"]};
        }}

        .srt-dashboard .srt-stat.flat .srt-stat-value {{
            color: {c["neutral"]};
        }}

        /* LEADERS / LAGGARDS */

        .srt-dashboard .srt-rank-section {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 8px;
            margin-top: 10px;
        }}

        .srt-dashboard .srt-rank-card {{
            min-width: 0;
            padding: 9px;
            background: {c["surface"]};
            border: 1px solid {c["border"]};
            border-radius: 8px;
        }}

        .srt-dashboard .srt-rank-title {{
            display: flex;
            align-items: center;
            gap: 6px;
            margin-bottom: 7px;
            font-size: 9px;
            font-weight: 750;
            letter-spacing: 0.5px;
            text-transform: uppercase;
            color: {c["text_secondary"]};
        }}

        .srt-dashboard .srt-rank-dot {{
            width: 6px;
            height: 6px;
            border-radius: 50%;
        }}

        .srt-dashboard .srt-rank-dot.up {{
            background: {c["bullish"]};
        }}

        .srt-dashboard .srt-rank-dot.down {{
            background: {c["bearish"]};
        }}

        .srt-dashboard .srt-rank-items {{
            display: flex;
            flex-wrap: wrap;
            gap: 5px;
        }}

        .srt-dashboard .srt-rank-chip {{
            display: inline-flex;
            align-items: center;
            gap: 5px;
            padding: 4px 7px;
            border: 1px solid {c["border"]};
            border-radius: 6px;
            background: {c["surface_alt"]};
            font-size: 9px;
            color: {c["text_secondary"]};
        }}

        .srt-dashboard .srt-rank-chip .value {{
            font-weight: 750;
            font-variant-numeric: tabular-nums;
        }}

        .srt-dashboard .srt-rank-chip.up .value {{
            color: {c["bullish"]};
        }}

        .srt-dashboard .srt-rank-chip.down .value {{
            color: {c["bearish"]};
        }}

        /* SEGMENT GROUPS */

        .srt-dashboard .srt-groups {{
            display: grid;
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 9px;
            margin-top: 11px;
        }}

        .srt-dashboard .srt-group {{
            min-width: 0;
            padding: 10px;
            background: {c["surface"]};
            border: 1px solid {c["border"]};
            border-radius: 9px;
            transition: box-shadow 0.2s ease;
        }}

        .srt-dashboard .srt-group:hover {{
            box-shadow: {c["shadow"]};
        }}

        .srt-dashboard .srt-group.wide {{
            grid-column: 1 / -1;
        }}

        .srt-dashboard .srt-group-header {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 7px;
            margin-bottom: 8px;
            padding-bottom: 7px;
            border-bottom: 1px solid {c["border"]};
        }}

        .srt-dashboard .srt-group-title {{
            display: flex;
            align-items: center;
            gap: 6px;
            font-size: 11px;
            font-weight: 750;
            color: {c["text"]};
        }}

        .srt-dashboard .srt-group-mark {{
            width: 3px;
            height: 13px;
            border-radius: 3px;
            background: {c["primary"]};
        }}

        .srt-dashboard .srt-count {{
            min-width: 21px;
            padding: 2px 6px;
            text-align: center;
            border-radius: 15px;
            background: {c["primary_light"]};
            color: {c["primary"]};
            font-size: 9px;
            font-weight: 750;
        }}

        /* HEATMAP TILES */

        .srt-dashboard .srt-grid {{
            display: grid;
            grid-template-columns: repeat(
                auto-fill,
                minmax(90px, 1fr)
            );
            gap: 6px;
        }}

        .srt-dashboard .srt-tile {{
            min-width: 0;
            padding: 7px 8px;
            border: 1px solid {c["border"]};
            border-radius: 7px;
            background: {c["surface_alt"]};
            transition:
                transform 0.15s ease,
                box-shadow 0.15s ease;
        }}

        .srt-dashboard .srt-tile:hover {{
            transform: translateY(-1px);
            box-shadow: {c["shadow_hover"]};
        }}

        .srt-dashboard .srt-tile .n {{
            display: block;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
            font-size: 9px;
            font-weight: 600;
            color: {c["text_secondary"]};
        }}

        .srt-dashboard .srt-tile .v {{
            display: block;
            margin-top: 3px;
            font-size: 14px;
            font-weight: 800;
            letter-spacing: -0.3px;
            font-variant-numeric: tabular-nums;
        }}

        .srt-dashboard .srt-tile.up {{
            border-left: 3px solid {c["bullish"]};
        }}

        .srt-dashboard .srt-tile.up .v {{
            color: {c["bullish"]};
        }}

        .srt-dashboard .srt-tile.down {{
            border-left: 3px solid {c["bearish"]};
        }}

        .srt-dashboard .srt-tile.down .v {{
            color: {c["bearish"]};
        }}

        .srt-dashboard .srt-tile.flat {{
            border-left: 3px solid {c["neutral"]};
        }}

        .srt-dashboard .srt-tile.flat .v {{
            color: {c["neutral"]};
        }}

        .srt-dashboard .srt-tile.stale {{
            opacity: 0.45;
            filter: grayscale(0.7);
        }}

        /* FOOTER */

        .srt-dashboard .srt-note {{
            margin-top: 10px;
            padding-top: 8px;
            border-top: 1px solid {c["border"]};
            font-size: 9px;
            line-height: 1.5;
            color: {c["text_muted"]};
        }}

        /* EMPTY STATE */

        .srt-dashboard .srt-empty {{
            padding: 13px;
            background: {c["surface"]};
            border: 1px solid {c["border"]};
            border-radius: 9px;
            color: {c["text_secondary"]};
            font-size: 11px;
            box-shadow: {c["shadow"]};
        }}

        /* RESPONSIVE */

        @media (max-width: 850px) {{

            .srt-dashboard .srt-groups {{
                grid-template-columns: 1fr;
            }}

            .srt-dashboard .srt-group.wide {{
                grid-column: auto;
            }}

        }}

        @media (max-width: 600px) {{

            .srt-dashboard .srt-card {{
                padding: 10px;
            }}

            .srt-dashboard .srt-summary {{
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }}

            .srt-dashboard .srt-rank-section {{
                grid-template-columns: 1fr;
            }}

            .srt-dashboard .srt-grid {{
                grid-template-columns: repeat(3, minmax(0, 1fr));
            }}

        }}

        </style>
        """,
        unsafe_allow_html=True,
    )



# ==========================================================
# HELPERS
# ==========================================================

def _rgba(hex_color: str, alpha: float) -> str:

    h = hex_color.lstrip("#")

    r = int(h[0:2], 16)
    g = int(h[2:4], 16)
    b = int(h[4:6], 16)

    return f"rgba({r},{g},{b},{alpha:.2f})"


def _clean(rows) -> List[dict]:
    """Keep rows with a usable name and numeric SRT."""

    out = []

    for r in rows or []:

        if not isinstance(r, dict):
            continue

        try:
            srt = float(r["srt"])
        except (KeyError, TypeError, ValueError):
            continue

        name = str(r.get("index_name") or "").strip()

        if not name:
            continue

        segment = next(
            (
                str(r[k]).strip()
                for k in _SEGMENT_KEYS
                if r.get(k)
            ),
            "",
        ) or _OTHER

        d = r.get("date")

        out.append({
            "name": name,
            "srt": srt,
            "segment": segment,
            "date": d if isinstance(d, date) else None,
        })

    return out


def _segment_title(segment: str) -> str:

    return re.sub(r"\s+Index$", "", segment) or segment


def _short(name: str, segment: str) -> str:

    if any(k in segment.lower() for k in _FULL_NAME_SEGMENTS):
        return name

    return re.sub(r"^Nifty\s*", "", name) or name


def _state(v: float) -> str:

    d = round(v, 2) - SRT_NEUTRAL

    if abs(d) < 1e-9:
        return "flat"

    return "up" if d > 0 else "down"


def _tile_bg(v: float) -> str:

    d = round(v, 2) - SRT_NEUTRAL

    if abs(d) < 1e-9:
        return COLOR_MAP["neutral-bg"]

    base = (
        COLOR_MAP["bullish"]
        if d > 0
        else COLOR_MAP["bearish"]
    )

    alpha = (
        0.12
        + 0.18 * min(
            abs(d) / SRT_FULL_SCALE,
            1.0,
        )
    )

    return _rgba(base, alpha)


def _tile(row: dict) -> str:

    stale = row["stale"]

    when = (
        row["date"].strftime("%d %b %Y")
        if row["date"]
        else "n/a"
    )

    tip = (
        f'{html.escape(row["name"])} · '
        f'{html.escape(_segment_title(row["segment"]))} · '
        f'SRT {row["srt"]:.2f} · {when}'
    )

    if stale:
        tip += " · stale"

    style = (
        ""
        if stale
        else f' style="background:{_tile_bg(row["srt"])}"'
    )

    state = "" if stale else _state(row["srt"])

    return (
        f'<div class="srt-tile {state}'
        f'{" stale" if stale else ""}"'
        f'{style} title="{tip}">'
        f'<span class="n">'
        f'{html.escape(_short(row["name"], row["segment"]))}'
        f'</span>'
        f'<span class="v">{row["srt"]:.2f}</span>'
        f'</div>'
    )


def _stat(label: str, value: str, kind: str = "") -> str:

    return (
        f'<div class="srt-stat {kind}">'
        f'<div class="srt-stat-label">{label}</div>'
        f'<div class="srt-stat-value">{value}</div>'
        f'</div>'
    )


def _rank_row(
    label: str,
    rows: List[dict],
    kind: str = "",
) -> str:

    direction = "up" if kind == "lead" else "down"

    chips = "".join(
        (
            f'<span class="srt-rank-chip {_state(r["srt"])}">'
            f'<span>{html.escape(_short(r["name"], r["segment"]))}</span>'
            f'<span class="value">{r["srt"]:.2f}</span>'
            f'</span>'
        )
        for r in rows
    )

    return (
        f'<div class="srt-rank-card">'
        f'<div class="srt-rank-title">'
        f'<span class="srt-rank-dot {direction}"></span>'
        f'{label}'
        f'</div>'
        f'<div class="srt-rank-items">{chips}</div>'
        f'</div>'
    )


def _segment_sort_key(segment: str):

    normalized = segment.strip().lower()

    # Match the configured order, ignoring case.
    for index, item in enumerate(_SEGMENT_ORDER):

        if normalized == item.lower():
            return (0, index, normalized)

    # Also recognize labels without the word "Index".
    normalized_short = re.sub(
        r"\s+index$",
        "",
        normalized,
    )

    for index, item in enumerate(_SEGMENT_ORDER):

        item_short = re.sub(
            r"\s+index$",
            "",
            item.lower(),
        )

        if normalized_short == item_short:
            return (0, index, normalized)

    if normalized == _OTHER.lower():
        return (2, 0, normalized)

    return (1, 0, normalized)


# ==========================================================
# SECTION
# ==========================================================

def handle_srt_section():

    # ------------------------------------------------------
    # STYLES
    # ------------------------------------------------------

    _render_srt_styles()

    # ------------------------------------------------------
    # LOAD DATA
    # ------------------------------------------------------

    data = _get_market_data()

    raw = data.get("all_index_srt")

    rows = _clean(raw)

    # ------------------------------------------------------
    # EMPTY STATE
    # ------------------------------------------------------

    if not rows:

        hint = (
            "SRT rows were returned without numeric values. "
            "Each row needs index_name, segment, date and srt."
            if raw
            else "No SRT data available."
        )

        st.markdown(
            '<div class="srt-dashboard">'
            '<div class="srt-empty">'
            '<strong>Index SRT</strong><br>'
            f'{html.escape(hint)}'
            '</div></div>',
            unsafe_allow_html=True,
        )

        st.write("")
        return

    # ------------------------------------------------------
    # DATA FRESHNESS
    # ------------------------------------------------------

    dates = [
        r["date"]
        for r in rows
        if r["date"]
    ]

    latest = max(dates) if dates else None

    for r in rows:

        r["stale"] = (
            latest is not None
            and (
                r["date"] is None
                or r["date"] < latest
            )
        )

    fresh = [
        r for r in rows
        if not r["stale"]
    ]

    stale = [
        r for r in rows
        if r["stale"]
    ]

    # ------------------------------------------------------
    # SUMMARY STATISTICS
    # ------------------------------------------------------

    vals = [
        r["srt"]
        for r in fresh
    ]

    above = sum(
        1 for v in vals
        if _state(v) == "up"
    )

    below = sum(
        1 for v in vals
        if _state(v) == "down"
    )

    flat = len(vals) - above - below

    median = (
        statistics.median(vals)
        if vals
        else None
    )

    summary = (
        _stat("Above 1.00", str(above), "up")
        + _stat("At 1.00", str(flat), "flat")
        + _stat("Below 1.00", str(below), "down")
        + _stat(
            "Median SRT",
            f"{median:.2f}" if median is not None else "—",
        )
    )

    as_of = (
        f'As of {latest.strftime("%d %b %Y")}'
        if latest
        else "Date unavailable"
    )

    # ------------------------------------------------------
    # LEADERS AND LAGGARDS
    # ------------------------------------------------------

    ranked = sorted(
        fresh,
        key=lambda r: r["srt"],
        reverse=True,
    )

    leaders = _rank_row(
        "Top 5 Leaders",
        ranked[:LEADERS_N],
        "lead",
    )

    laggards = _rank_row(
        "Top 5 Laggards",
        list(reversed(ranked[-LEADERS_N:])),
        "lag",
    )

    # ------------------------------------------------------
    # SEGMENT GROUPING
    # ------------------------------------------------------

    buckets = {}

    for r in rows:

        buckets.setdefault(
            r["segment"],
            [],
        ).append(r)

    blocks = []

    for segment in sorted(
        buckets,
        key=_segment_sort_key,
    ):

        items = sorted(
            buckets[segment],
            key=lambda r: (
                r["stale"],
                -r["srt"],
            ),
        )

        wide = (
            " wide"
            if len(items) >= WIDE_GROUP_MIN
            else ""
        )

        tiles = "".join(
            _tile(r)
            for r in items
        )

        blocks.append(
            f'<div class="srt-group{wide}">'

            f'<div class="srt-group-header">'

            f'<div class="srt-group-title">'
            f'<span class="srt-group-mark"></span>'
            f'{html.escape(_segment_title(segment))}'
            f'</div>'

            f'<span class="srt-count">{len(items)}</span>'

            f'</div>'

            f'<div class="srt-grid">'
            f'{tiles}'
            f'</div>'

            f'</div>'
        )

    # ------------------------------------------------------
    # INFORMATION NOTE
    # ------------------------------------------------------

    note = (
        f'SRT reference level: {SRT_NEUTRAL:.2f}. '
        f'Green indicates above reference; '
        f'red indicates below reference. '
        f'Tiles are sorted high to low within each segment.'
    )

    if stale:

        stale_items = []

        for r in stale:

            stale_date = (
                r["date"].strftime("%d %b %Y")
                if r["date"]
                else "no date"
            )

            stale_items.append(
                f'{html.escape(r["name"])} ({stale_date})'
            )

        names = ", ".join(stale_items)

        note += (
            f' Excluded from summary statistics '
            f'(stale data): {names}.'
        )

    # ------------------------------------------------------
    # FINAL RENDER
    # ------------------------------------------------------

    st.markdown(
        '<div class="srt-dashboard">'

        '<div class="srt-card">'

        # Header
        '<div class="srt-head">'

        '<div class="srt-heading">'
        '<span class="srt-heading-mark"></span>'
        '<div>'
        '<div class="srt-title">Index SRT</div>'
        f'<div class="srt-title sub">{as_of}</div>'
        '</div>'
        '</div>'

        '</div>'

        # Summary
        f'<div class="srt-summary">{summary}</div>'

        # Leaders and laggards
        '<div class="srt-rank-section">'
        f'{leaders}'
        f'{laggards}'
        '</div>'

        # Segment groups
        '<div class="srt-groups">'
        f'{"".join(blocks)}'
        '</div>'

        # Footer
        f'<div class="srt-note">{note}</div>'

        '</div>'
        '</div>',

        unsafe_allow_html=True,
    )

    st.write("")
