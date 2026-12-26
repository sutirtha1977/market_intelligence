"""NSE surveillance lists: shaping the answers and searching them."""

from datetime import date
from types import SimpleNamespace

import pytest

from operations.surveillance.surveillance_view import distribution, level, matching, overlaps, table_html
from services.market import nse_status_service
from services.market import nse_surveillance_service as service

BAN_FILE = b"Securities in Ban For Trade Date 28-DEC-2026:\n1,AAA\n2,BBB\n"


def test_ban_file_is_read_with_its_trade_date():
    assert service.ban_rows(BAN_FILE) == [
        {"Symbol": "AAA", "Trade date": "28-Dec-2026"},
        {"Symbol": "BBB", "Trade date": "28-Dec-2026"},
    ]
    assert service.ban_rows(BAN_FILE.splitlines()[0]) == []


@pytest.mark.parametrize("content", [b"", b"<html>blocked</html>", BAN_FILE + b"oops\n"])
def test_ban_rows_rejects_an_unfamiliar_file(content):
    with pytest.raises(ValueError):
        service.ban_rows(content)


def test_ban_list_looks_at_the_next_trading_day_first():
    # Friday 25 December 2026 is a holiday, so after Thursday comes Monday.
    days = service.ban_days(date(2026, 12, 24), {date(2026, 12, 25)})
    assert days[:3] == [date(2026, 12, 29), date(2026, 12, 28), date(2026, 12, 24)]


def test_lists_are_read_from_the_client(monkeypatch):
    client = SimpleNamespace(
        get_asm_stocks=lambda: [SimpleNamespace(
            symbol="AAA", company_name="Aaa Ltd", indicator="LTASM - I", time="t")],
        get_gsm_stocks=lambda: [SimpleNamespace(
            symbol="BBB", company="Bbb Ltd", stage=0, isin="X")],
    )
    monkeypatch.setattr(nse_status_service, "_client", lambda: client)
    assert service.get_asm_stocks()[0]["Indicator"] == "LTASM - I"
    assert service.get_gsm_stocks()[0]["Stage"] == 0


def test_search_and_stages():
    rows = [{"Symbol": "AAA", "Company": None, "Stage": 2},
            {"Symbol": "BBB", "Company": "Bright Ltd", "Stage": 0}]
    assert matching(rows, " bright ") == rows[1:]
    assert level("LTASM - IV") == 4 and level("2") == 2 and level(None) is None
    assert distribution(rows, "Stage") == [("Stage 0", 1), ("Stage 2", 1)]


def test_overlaps_needs_two_different_lists():
    one, two = {"Symbol": "AAA"}, {"Symbol": "BBB"}
    found = overlaps({"GSM": [one, one, two], "F&O ban": [two], "ASM long term": None})
    assert found == [("BBB", ["GSM", "F&O ban"])]


def test_table_escapes_text_from_nse():
    html = table_html([{"Symbol": "<b>", "Company": "A & B", "Stage": "1"}], "Stage")
    assert "&lt;b&gt;" in html and "A &amp; B" in html


INDICATORS = {
    "Symbol": ["AAA", "BBB", "CCC"],
    "Series": ["EQ", "EQ", "BE"],
    "Short_Term_Additional_Surveillance_Measure (Short Term ASM)": ["1", "100", ""],
}


def test_short_term_rows_keeps_only_listed_securities():
    assert service.short_term_rows(INDICATORS, date(2026, 12, 24)) == [
        {"Symbol": "AAA", "Series": "EQ", "Stage": "1", "As of": "24-Dec-2026"}
    ]
    with pytest.raises(ValueError):
        service.short_term_rows({"Symbol": []}, date(2026, 12, 24))


def test_short_term_list_steps_back_to_the_last_file(monkeypatch):
    class StatusCodeError(Exception):
        pass

    def indicators(day):
        if day != "24-12-2026":
            raise StatusCodeError("404")
        return INDICATORS

    client = SimpleNamespace(get_surveillance_indicators=indicators)
    monkeypatch.setattr(nse_status_service, "_client", lambda: client)
    rows = service.get_short_term_stocks(date(2026, 12, 25), set())
    assert rows[0]["As of"] == "24-Dec-2026"
