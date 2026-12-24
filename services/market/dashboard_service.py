"""Data for the home dashboard, read over a single pooled connection."""

from collections.abc import Callable
from typing import Any

from config.db_config import ASSET_TABLE_CONFIG, NSE_INDEX, asset_tables
from config.logger import log
from database.query import fetch_one, fetch_rows, read_cursor


def _latest_vix(cur) -> dict[str, Any] | None:
    return fetch_one(
        f"""
        SELECT date, vix, vix_change, vix_percentile, vix_regime, vix_signal
        FROM {ASSET_TABLE_CONFIG[NSE_INDEX]["vix"]}
        ORDER BY date DESC
        LIMIT 1
        """,
        cur=cur,
    )


def _latest_index_srt(cur) -> list[dict[str, Any]]:
    """Latest daily SRT per index, excluding India VIX (one index probe each)."""
    tables = ASSET_TABLE_CONFIG[NSE_INDEX]
    return fetch_rows(
        f"""
        SELECT s.name AS index_name, s.exchange AS index_segment, latest.date, latest.srt
        FROM {tables["symbol"]} s
        CROSS JOIN LATERAL (
            SELECT date, srt
            FROM {tables["srt"]}
            WHERE index_id = s.symbol_id AND timeframe = '1d'
            ORDER BY date DESC
            LIMIT 1
        ) latest
        WHERE UPPER(TRIM(s.name)) <> 'INDIA VIX'
        ORDER BY s.symbol_id
        """,
        cur=cur,
    )


def _latest_quote(cur, asset_key: str, symbol: str) -> dict[str, Any] | None:
    """Latest daily close; a zero adjusted close means "not provided"."""
    tables = asset_tables(asset_key)
    return fetch_one(
        f"""
        SELECT p.date,
               COALESCE(NULLIF(p.adj_close, 0), p.close) AS value,
               p.pct_price_change AS pct_change
        FROM {tables["symbol"]} s
        JOIN {tables["price"]} p ON p.symbol_id = s.symbol_id
        WHERE UPPER(TRIM(s.symbol)) = UPPER(TRIM(%s))
          AND p.timeframe = '1d'
        ORDER BY p.date DESC
        LIMIT 1
        """,
        (symbol,),
        cur,
    )


def get_market_snapshot() -> dict[str, Any]:
    """Return vix, index_srt, usd_inr and gold.

    A section that fails is logged and returned as None so one missing table
    does not blank the page. If every section fails, the last error is raised.
    """
    sections: dict[str, Callable[[Any], Any]] = {
        "vix": _latest_vix,
        "index_srt": _latest_index_srt,
        "usd_inr": lambda cur: _latest_quote(cur, "yahoo_forex", "USDINR=X"),
        "gold": lambda cur: _latest_quote(cur, "yahoo_commodity", "GC=F"),
    }
    snapshot: dict[str, Any] = {}
    failure: Exception | None = None
    with read_cursor() as cur:
        for name, load in sections.items():
            try:
                snapshot[name] = load(cur)
            except Exception as exc:
                cur.connection.rollback()  # clear the aborted transaction
                log(f"Dashboard section '{name}' failed: {exc}", "error")
                snapshot[name] = None
                failure = exc
    if failure is not None and all(value is None for value in snapshot.values()):
        raise failure
    return snapshot
