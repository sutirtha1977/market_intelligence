"""Live NSE market status and institutional activity, read through `financeindia`.

The library reads NSE's public pages, which can refuse or rate-limit requests,
so callers cache the results and nothing here is stored.
"""

from collections.abc import Iterable
from datetime import date, timedelta
from functools import lru_cache
from typing import Any

from config.logger import log

# How many trading days to look back for the newest published FII statistics.
FII_LOOKBACK = 4
STATS_COLUMNS = (
    "Buy contracts", "Buy (₹ cr)", "Sell contracts", "Sell (₹ cr)",
    "Open interest contracts", "Open interest (₹ cr)",
)


@lru_cache(maxsize=1)
def _client():
    """One client for every call, so NSE's cookies are reused."""
    # Imported here so a missing package only affects this page.
    import financeindia

    return financeindia.FinanceClient()


def get_market_status() -> list[dict[str, Any]]:
    """One row per NSE market segment."""
    return [
        {"market": s.market, "status": s.status, "index": s.index}
        for s in _client().get_market_status().market_state
        if s.market  # NSE also sends an index-only entry with no market
    ]


def get_fii_dii_activity() -> list[dict[str, Any]]:
    """Latest published FII and DII cash market figures, in ₹ crore."""
    return [
        {"category": r.category, "date": r.date, "buy": r.buy_value,
         "sell": r.sell_value, "net": r.net_value}
        for r in _client().get_fii_dii_activity()
    ]


def _number(cell: Any) -> float | None:
    try:
        return float(str(cell).replace(",", "").strip())
    except ValueError:
        return None


def stats_rows(sheet: Iterable[Iterable[Any]]) -> list[dict[str, Any]]:
    """Data rows of the FII statistics sheet: a name followed by six figures."""
    rows = []
    for cells in sheet:
        cells = list(cells)
        if len(cells) < 7 or not str(cells[0]).strip():
            continue
        figures = [_number(cell) for cell in cells[1:7]]
        if None not in figures:
            rows.append({"Instrument": str(cells[0]).strip(),
                         **dict(zip(STATS_COLUMNS, figures, strict=True))})
    return rows


def parse_fii_stats(content: bytes) -> list[dict[str, Any]]:
    """Read NSE's `.xls` file. An unreadable or unfamiliar file raises."""
    import xlrd

    sheet = xlrd.open_workbook(file_contents=content).sheet_by_index(0)
    rows = stats_rows(sheet.row_values(i) for i in range(sheet.nrows))
    if not rows:
        raise ValueError("The FII statistics file has an unfamiliar layout")
    return rows


def candidate_days(today: date, holidays: set[date], count: int = FII_LOOKBACK) -> list[date]:
    """Today and the trading days before it, newest first."""
    days, day = [], today
    while len(days) < count:
        if day.weekday() < 5 and day not in holidays:
            days.append(day)
        day -= timedelta(days=1)
    # Today is always tried first, in case of a special session.
    return days if days[0] == today else [today, *days]


def _no_file(exc: Exception) -> bool:
    """NSE answers 404 when it has published nothing for that date."""
    # Matched by name, so the check works without importing the library here.
    return type(exc).__name__ == "StatusCodeError" and "404" in str(exc)


def get_fii_stats(today: date, holidays: set[date]) -> dict[str, Any]:
    """Statistics for `today`, or else the newest earlier trading day that has a file."""
    client = _client()
    failure: Exception | None = None
    for day in candidate_days(today, holidays):
        try:
            content = client.get_fii_stats(f"{day:%d-%m-%Y}")
            return {"date": day, "rows": parse_fii_stats(content)}
        except Exception as exc:
            if not _no_file(exc):
                raise  # NSE is refusing or unreachable; earlier days would fail too
            log(f"No FII statistics for {day}: {exc}", "warning")
            failure = exc
    raise LookupError("No FII statistics file found for recent trading days") from failure
