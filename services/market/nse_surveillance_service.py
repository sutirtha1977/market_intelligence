"""NSE surveillance lists, read through `financeindia`. Nothing is stored.

In financeindia 0.5.0 `get_asm_stocks` returns only the long-term ASM list, and
`get_short_ban_stocks` is the same request as `get_fo_sec_ban`. Short-term ASM is
therefore read from NSE's daily indicator file, `get_surveillance_indicators`.
The F&O ban list comes from NSE's daily ban file, `get_fo_ban_list_raw`, because
the live `get_fo_sec_ban` answer came back with no stocks while the file had five.
"""

from datetime import date, timedelta
from typing import Any

from config.logger import log

# The client is shared with Market Status, so NSE's cookies are reused.
from services.market import nse_status_service as nse


def get_asm_stocks() -> list[dict[str, Any]]:
    """Long-term Additional Surveillance Measure list."""
    return [
        {"Symbol": s.symbol, "Company": s.company_name,
         "Indicator": s.indicator, "As of": s.time}
        for s in nse._client().get_asm_stocks()
    ]


def get_gsm_stocks() -> list[dict[str, Any]]:
    """Graded Surveillance Measure list."""
    return [
        {"Symbol": s.symbol, "Company": s.company, "Stage": s.stage, "ISIN": s.isin}
        for s in nse._client().get_gsm_stocks()
    ]


def ban_rows(content: bytes) -> list[dict[str, Any]]:
    """Securities in NSE's ban file: a title naming the trade date, then `1,SYMBOL` lines."""
    lines = [line.strip() for line in content.decode("utf-8-sig").splitlines() if line.strip()]
    if not lines or not lines[0].lower().startswith("securities in ban for trade date"):
        raise ValueError("The F&O ban file has an unfamiliar layout")
    traded = lines[0].rstrip(":").split()[-1].title()
    rows = []
    for line in lines[1:]:
        number, _, symbol = line.partition(",")
        if not number.strip().isdigit() or not symbol.strip():
            raise ValueError("The F&O ban file has an unfamiliar layout")
        rows.append({"Symbol": symbol.strip(), "Trade date": traded})
    return rows


def ban_days(today: date, holidays: set[date]) -> list[date]:
    """Trade dates to try, newest first: NSE publishes the next day's file in the evening."""
    ahead, day = [], today
    while len(ahead) < 2:
        day += timedelta(days=1)
        if day.weekday() < 5 and day not in holidays:
            ahead.append(day)
    return ahead[::-1] + nse.candidate_days(today, holidays)


def get_fo_ban_stocks(today: date, holidays: set[date]) -> list[dict[str, Any]]:
    """The newest published F&O ban list."""
    client = nse._client()
    failure: Exception | None = None
    for day in ban_days(today, holidays):
        try:
            content = client.get_fo_ban_list_raw(f"{day:%d-%m-%Y}")
        except Exception as exc:
            if not nse._no_file(exc):
                raise  # NSE is refusing or unreachable; earlier days would fail too
            failure = exc
            continue
        return ban_rows(content)
    raise LookupError("No F&O ban file found for recent trading days") from failure


def short_term_rows(columns: dict[str, list[str]], day: date) -> list[dict[str, Any]]:
    """Securities with a short-term ASM stage in the indicator file.

    The file marks a security that is not listed with 100 or a blank.
    """
    stages = next((v for name, v in columns.items() if "Short Term ASM" in name), None)
    symbols = columns.get("Symbol")
    series = columns.get("Series")
    if stages is None or symbols is None or series is None:
        raise ValueError("The surveillance indicator file has an unfamiliar layout")
    return [
        {"Symbol": symbol, "Series": kind, "Stage": stage, "As of": f"{day:%d-%b-%Y}"}
        for symbol, kind, stage in zip(symbols, series, stages, strict=True)
        if stage not in ("", "100")
    ]


def get_short_term_stocks(today: date, holidays: set[date]) -> list[dict[str, Any]]:
    """Short-term ASM from today's file, or else the newest earlier trading day's."""
    client = nse._client()
    failure: Exception | None = None
    for day in nse.candidate_days(today, holidays):
        try:
            columns = client.get_surveillance_indicators(f"{day:%d-%m-%Y}")
        except Exception as exc:
            if not nse._no_file(exc):
                raise  # NSE is refusing or unreachable; earlier days would fail too
            log(f"No surveillance indicator file for {day}: {exc}", "warning")
            failure = exc
            continue
        return short_term_rows(columns, day)
    raise LookupError("No surveillance indicator file found for recent trading days") from failure
