"""SRT above price as two panes with one date axis and one cursor.

Python prepares the data; `compare_chart.html` draws it with the same chart
library as the price chart.
"""

import json
from functools import lru_cache
from pathlib import Path

import pandas as pd
import streamlit as st

from core.components import display_decimals
from core.tokens import active_palette
from operations.common.price_chart import INTEGRITY, LIBRARY

HEIGHT = 640


def build_payload(
    data: pd.DataFrame, name: str, low: float, high: float, palette: dict[str, str]
) -> dict:
    """Translate `date`, `srt` and `close` rows into the template's data object.

    `low` and `high` are the lowest and highest SRT stored for the index.
    """
    rows = data[["srt", "close"]].copy()
    rows.insert(0, "time", data["date"].dt.strftime("%Y-%m-%d"))
    levels = [
        {"value": float(value), "color": palette[tone], "title": title}
        for value, tone, title in ((high, "down", "Historical high"),
                                   (low, "up", "Historical low"))
        if pd.notna(value)
    ]
    return {
        "name": name,
        "theme": palette,
        "decimals": display_decimals(data["close"].to_numpy()),
        "rows": json.loads(rows.to_json(orient="records")),
        "levels": levels,
    }


@lru_cache(maxsize=1)
def _template() -> str:
    page = Path(__file__).with_name("compare_chart.html").read_text(encoding="utf-8")
    return page.replace("__LIBRARY__", LIBRARY).replace("__INTEGRITY__", INTEGRITY)


def render_page(payload: dict) -> str:
    """Embed the payload. `<` is escaped so data cannot close the script tag."""
    return _template().replace("__DATA__", json.dumps(payload).replace("<", "\\u003c"))


def render_compare_chart(data: pd.DataFrame, name: str, low: float, high: float) -> None:
    """Draw SRT above the closing price in the active theme."""
    payload = build_payload(data, name, low, high, active_palette())
    st.iframe(render_page(payload), height=HEIGHT, alt=f"SRT and price for {name}")
