"""NSE surveillance lists, read through `financeindia`. Nothing is stored.

In financeindia 0.5.0 `get_asm_stocks` returns only the long-term ASM list, and
`get_short_ban_stocks` is the same request as `get_fo_sec_ban`. Short-term ASM is
therefore read from NSE's daily indicator file, `get_surveillance_indicators`.
"""

from datetime import date
from typing import Any

from config.logger import log

# The client is shared with Market Status, so NSE's cookies are reused.
from services.market import nse_status_service as nse

BAN_INDEX = "SECURITIES IN F&O BAN PERIOD"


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


def ban_rows(answer: Any) -> list[dict[str, Any]]:
    """Securities from NSE's ban list answer. An unfamiliar answer raises."""
    items = answer.get("data") if isinstance(answer, dict) else answer
    if not isinstance(items, list):
        raise ValueError("The F&O ban list has an unfamiliar layout")
    rows = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("The F&O ban list has an unfamiliar layout")
        symbol = item.get("symbol")
        if not symbol or symbol == BAN_INDEX:  # NSE can lead with an index summary row
            continue
        rows.append({
            "Symbol": symbol,
            "Company": (item.get("meta") or {}).get("companyName"),
            "Last price": nse._number(item.get("lastPrice")),
            "Change %": nse._number(item.get("pChange")),
        })
    return rows


def get_fo_sec_ban() -> list[dict[str, Any]]:
    """Securities currently in the F&O ban period."""
    return ban_rows(nse._client().get_fo_sec_ban())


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
