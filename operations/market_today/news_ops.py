"""Latest market headlines."""

from html import escape

import pandas as pd
import streamlit as st

from config.logger import log
from core.components import section_title
from services.common.news_service import fetch_news

NEWS_LIMIT = 15
NEWS_SOURCE = "Economic Times"
NEWS_TZ = "Asia/Kolkata"


@st.cache_data(ttl="5m", show_spinner=False)
def _load_news(limit: int = NEWS_LIMIT) -> tuple[pd.DataFrame, str]:
    """Headlines and the fetch time. Failures raise, so they are not cached."""
    news = fetch_news("Markets", limit=limit)
    if news.empty:
        raise ValueError("The news feed returned no headlines")
    return news, f"{pd.Timestamp.now(tz=NEWS_TZ):%H:%M}"


def day_label(day, today) -> str:
    """Today, Yesterday, a short date, or Earlier when undated."""
    if day is None:
        return "Earlier"
    age = (today - day).days
    return {0: "Today", 1: "Yesterday"}.get(age, f"{day:%a %d %b}")


def _news_html(news: pd.DataFrame) -> str:
    today = pd.Timestamp.now(tz=NEWS_TZ).date()
    parts, current = [], None
    for item in news.itertuples(index=False):
        dated = pd.notna(item.published_dt)
        local = item.published_dt.tz_convert(NEWS_TZ) if dated else None
        label = day_label(local.date() if dated else None, today)
        if label != current:
            parts.append(f'<div class="day">{escape(label)}</div>')
            current = label
        title = escape(item.title)
        if item.link:
            title = (
                f'<a href="{escape(item.link, quote=True)}" target="_blank" '
                f'rel="noopener noreferrer">{title}</a>'
            )
        clock = f"{local:%H:%M}" if dated else "—"
        parts.append(f'<div class="item"><time>{clock}</time><span>{title}</span></div>')
    return f'<div class="mi-news">{"".join(parts)}</div>'


@st.fragment(run_every="300s")
def render_news(limit: int = NEWS_LIMIT) -> None:
    """Headline list that refreshes itself every five minutes."""
    try:
        news, fetched_at = _load_news(limit)
    except Exception as exc:
        log(f"News feed unavailable: {exc}", "warning")
        section_title("Market news", NEWS_SOURCE)
        st.caption("Headlines can't be reached right now. They retry every five minutes.")
        return
    section_title("Market news", f"{NEWS_SOURCE}, updated {fetched_at} IST")
    st.html(_news_html(news))
