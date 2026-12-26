"""Market Status: reading NSE's figures."""

from datetime import date

import pytest

from services.market import nse_status_service as nse


def test_stats_rows_keep_only_data_rows():
    sheet = [
        ["FII DERIVATIVES STATISTICS FOR 24-Dec-2026", "", "", "", "", "", ""],
        ["", "BUY", "", "SELL", "", "OPEN INTEREST", ""],
        ["", "No. of contracts", "Amt", "No. of contracts", "Amt", "No. of contracts", "Amt"],
        ["INDEX FUTURES", 10.0, "1,200.50", 8.0, 900.0, 50.0, 6000.0],
        ["Notes:", "", "", "", "", "", ""],
    ]
    rows = nse.stats_rows(sheet)
    assert [r["Instrument"] for r in rows] == ["INDEX FUTURES"]
    assert rows[0]["Buy (₹ cr)"] == 1200.5


def test_candidate_days_skip_weekend_and_holiday():
    # Saturday 26 Dec; Friday 25 Dec is a holiday.
    days = nse.candidate_days(date(2026, 12, 26), {date(2026, 12, 25)}, count=2)
    assert days == [date(2026, 12, 26), date(2026, 12, 24), date(2026, 12, 23)]


class StatusCodeError(Exception):
    """Stands in for the library's error of the same name."""


def test_stats_fall_back_to_the_latest_published_day(monkeypatch):
    class Client:
        def get_fii_stats(self, day):
            if day != "24-12-2026":
                raise StatusCodeError("HTTP 404: no file")
            return b"file"

    monkeypatch.setattr(nse, "_client", Client)
    monkeypatch.setattr(nse, "parse_fii_stats", lambda _: [{"Instrument": "INDEX FUTURES"}])
    assert nse.get_fii_stats(date(2026, 12, 26), {date(2026, 12, 25)})["date"] == date(2026, 12, 24)


def test_unreachable_nse_is_not_retried_day_by_day(monkeypatch):
    calls = []

    class Client:
        def get_fii_stats(self, day):
            calls.append(day)
            raise ConnectionError("blocked")

    monkeypatch.setattr(nse, "_client", Client)
    with pytest.raises(ConnectionError):
        nse.get_fii_stats(date(2026, 12, 24), set())
    assert len(calls) == 1
