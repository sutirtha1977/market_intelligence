"""NSE cash-session status: the single definition used across the app."""

from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Literal
from zoneinfo import ZoneInfo

from config.db_config import ASSET_TABLE_CONFIG
from database.query import fetch_rows

IST = ZoneInfo("Asia/Kolkata")
PRE_OPEN, OPEN, CLOSE = time(9, 0), time(9, 15), time(15, 30)


@dataclass(frozen=True)
class MarketSession:
    state: Literal["open", "pre", "closed"]
    label: str
    now: datetime


def get_upcoming_holidays(limit: int = 10) -> list[dict]:
    """Holidays from today (IST) onward: holiday_date, day_name, holiday_name."""
    table = ASSET_TABLE_CONFIG["reference"]["nse_holidays"]
    return fetch_rows(
        f"""
        SELECT holiday_date, day_name, holiday_name
        FROM {table}
        WHERE holiday_date >= %s
        ORDER BY holiday_date
        LIMIT %s
        """,
        (datetime.now(IST).date(), limit),
    )


def get_market_session(
    holidays: set[date] | frozenset[date] = frozenset(),
    now: datetime | None = None,
) -> MarketSession:
    """Status for regular NSE hours. Special sessions are not modelled."""
    now = now or datetime.now(IST)
    if now.weekday() >= 5:
        return MarketSession("closed", "NSE closed, weekend", now)
    if now.date() in holidays:
        return MarketSession("closed", "NSE closed, holiday", now)
    clock = now.time()
    if PRE_OPEN <= clock < OPEN:
        return MarketSession("pre", "NSE pre-open", now)
    if OPEN <= clock <= CLOSE:
        return MarketSession("open", "NSE open", now)
    return MarketSession("closed", "NSE closed", now)
