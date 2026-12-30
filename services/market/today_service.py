"""Stored figures for Market View. Reads only."""

from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from config.db_config import (
    ASSET_TABLE_CONFIG,
    COMMODITY,
    CRYPTO,
    FOREX,
    GLOBAL_INDEX,
    NSE_INDEX,
    asset_tables,
)
from config.logger import log
from database.query import fetch_one, fetch_rows, read_cursor

# (label, stored symbol) for each group, in display order.
INSTRUMENTS: dict[str, tuple[str, tuple[tuple[str, str], ...]]] = {
    "india": (NSE_INDEX, (
        ("India VIX", "India VIX"),
        ("Nifty 50", "Nifty 50"),
        ("Nifty Bank", "Nifty Bank"),
        ("Nifty Fin Service", "Nifty Fin Service"),
        ("Nifty Midcap Select", "NIFTY MID SELECT"),
    )),
    "global": (GLOBAL_INDEX, (
        ("Dow Jones Industrial", "^DJI"),
        ("NASDAQ 100", "^NDX"),
        ("S&P 500", "^GSPC"),
        ("Nikkei 225", "^N225"),
        ("Hang Seng", "^HSI"),
        ("DAX", "^GDAXI"),
    )),
    "commodities": (COMMODITY, (("Brent Crude", "BZ=F"), ("Gold", "GC=F"), ("Silver", "SI=F"))),
    "forex": (FOREX, (("USD/INR", "USDINR=X"),)),
    "crypto": (CRYPTO, (("Bitcoin", "BTC-USD"), ("Ethereum", "ETH-USD"))),
}

# Stored exchange value -> heading, for the gainers and losers.
MOVER_GROUPS = {"Broad Market Index": "Broad market", "Sectoral Index": "Sectoral"}
MOVER_COUNT = 3
HISTORY_BARS = 30


def quote(label: str, history: list[tuple[date, float]]) -> dict[str, Any]:
    """Latest close and its change against the previous one. `history` is oldest first."""
    day, close = history[-1] if history else (None, None)
    previous = history[-2][1] if len(history) > 1 else None
    change = None if previous is None else close - previous
    return {
        "label": label,
        "date": day,
        "close": close,
        "change": change,
        "pct": None if change is None else change / previous * 100,
        "history": [value for _, value in history],
    }


def rank_movers(rows: list[dict[str, Any]], count: int = MOVER_COUNT) -> dict[str, Any]:
    """Gainers and losers among the indices that share the newest date.

    Each row needs name, date, close and previous.
    """
    dated = [row for row in rows if row["previous"]]
    latest = max((row["date"] for row in dated), default=None)
    ranked = sorted(
        (
            {"name": row["name"], "close": row["close"], "pct": (row["close"] / row["previous"] - 1) * 100}
            for row in dated
            if row["date"] == latest
        ),
        key=lambda item: item["pct"],
    )
    return {
        "date": latest,
        "total": len(ranked),
        "gainers": [item for item in reversed(ranked) if item["pct"] > 0][:count],
        "losers": [item for item in ranked if item["pct"] < 0][:count],
    }


def _quotes(cur, asset_key: str, members: tuple[tuple[str, str], ...]) -> list[dict[str, Any]]:
    """Every instrument of one market, read in a single statement."""
    tables = asset_tables(asset_key)
    rows = fetch_rows(
        f"""
        SELECT wanted.symbol, bar.date, bar.close
        FROM unnest(%s::text[]) AS wanted(symbol)
        JOIN {tables["symbol"]} s ON UPPER(TRIM(s.symbol)) = UPPER(wanted.symbol)
        CROSS JOIN LATERAL (
            SELECT date, close FROM {tables["price"]}
            WHERE symbol_id = s.symbol_id AND timeframe = '1d' AND close > 0
            ORDER BY date DESC
            LIMIT %s
        ) bar
        ORDER BY bar.date
        """,
        ([symbol for _, symbol in members], HISTORY_BARS),
        cur,
    )
    history: dict[str, list[tuple[date, float]]] = {symbol: [] for _, symbol in members}
    for row in rows:
        history[row["symbol"]].append((row["date"], float(row["close"])))
    return [quote(label, history[symbol][-HISTORY_BARS:]) for label, symbol in members]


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


def _nifty_srt(cur) -> dict[str, Any] | None:
    tables = asset_tables(NSE_INDEX)
    return fetch_one(
        f"""
        SELECT r.date, r.srt
        FROM {tables["srt"]} r
        JOIN {tables["symbol"]} s ON s.symbol_id = r.index_id
        WHERE UPPER(TRIM(s.symbol)) = UPPER(%s) AND r.timeframe = '1d'
        ORDER BY r.date DESC
        LIMIT 1
        """,
        ("Nifty 50",),
        cur,
    )


def _movers(cur) -> dict[str, dict[str, Any]]:
    tables = asset_tables(NSE_INDEX)
    rows = fetch_rows(
        f"""
        SELECT s.exchange, s.name, bar.date, bar.close,
               (SELECT p.close FROM {tables["price"]} p
                WHERE p.symbol_id = s.symbol_id AND p.timeframe = '1d' AND p.close > 0
                  AND p.date < bar.date
                ORDER BY p.date DESC LIMIT 1) AS previous
        FROM {tables["symbol"]} s
        CROSS JOIN LATERAL (
            SELECT date, close FROM {tables["price"]}
            WHERE symbol_id = s.symbol_id AND timeframe = '1d' AND close > 0
            ORDER BY date DESC LIMIT 1
        ) bar
        WHERE s.exchange = ANY(%s) AND s.is_active = TRUE
        """,
        (list(MOVER_GROUPS),),
        cur,
    )
    return {
        exchange: rank_movers([row for row in rows if row["exchange"] == exchange])
        for exchange in MOVER_GROUPS
    }


def trading_days_before(today: date, holiday: date, holidays: set[date]) -> int:
    """Weekdays from today up to the holiday that are not exchange holidays."""
    days = (today + timedelta(days=offset) for offset in range((holiday - today).days))
    return sum(day.weekday() < 5 and day not in holidays for day in days)


def get_today_snapshot() -> dict[str, Any]:
    """Every section of the page. A section that fails is logged and returned as None."""
    sections: dict[str, Callable[[Any], Any]] = {
        name: (lambda cur, a=asset, m=members: _quotes(cur, a, m))
        for name, (asset, members) in INSTRUMENTS.items()
    }
    sections["srt"] = _nifty_srt
    sections["vix"] = _latest_vix
    sections["movers"] = _movers

    snapshot: dict[str, Any] = {}
    failure: Exception | None = None
    with read_cursor() as cur:
        for name, load in sections.items():
            try:
                snapshot[name] = load(cur)
            except Exception as exc:
                cur.connection.rollback()  # clear the aborted transaction
                log(f"Today's view section '{name}' failed: {exc}", "error")
                snapshot[name] = None
                failure = exc
    if failure is not None and all(value is None for value in snapshot.values()):
        raise failure
    return snapshot
