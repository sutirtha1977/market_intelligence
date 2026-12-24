"""Market headlines from RSS. No Streamlit imports, so jobs can reuse it."""

from email.utils import parsedate_to_datetime

import feedparser
import pandas as pd
import requests

FEEDS = {
    "Markets": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
}

_HEADERS = {"User-Agent": "Mozilla/5.0 (MarketAnalytics)"}
_COLUMNS = ["title", "link", "published", "published_dt", "source"]


def _parse_dt(value: str):
    try:
        return parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None


def _safe_link(link: str) -> str:
    """Feed content is untrusted: only plain web links are kept."""
    return link if link.startswith(("https://", "http://")) else ""


def fetch_news(feed: str = "Markets", limit: int = 10, timeout: int = 8) -> pd.DataFrame:
    """Return the latest headlines, newest first. Raises when the feed fails."""
    # feedparser has no timeout of its own, so download with requests first.
    response = requests.get(FEEDS[feed], headers=_HEADERS, timeout=timeout)
    response.raise_for_status()

    rows = [
        {
            "title": entry.get("title", "").strip(),
            "link": _safe_link(entry.get("link", "")),
            "published": entry.get("published", ""),
            "published_dt": _parse_dt(entry.get("published", "")),
            "source": feed,
        }
        for entry in feedparser.parse(response.content).entries
    ]
    news = pd.DataFrame(rows, columns=_COLUMNS)
    if news.empty:
        return news
    news["published_dt"] = pd.to_datetime(news["published_dt"], utc=True)
    return (
        news[news["title"] != ""]
        .drop_duplicates(subset=["title", "link"])
        .sort_values("published_dt", ascending=False, na_position="last")
        .head(limit)
        .reset_index(drop=True)
    )
