"""NSE security bhavcopy: files, downloads and price updates.

Downloads run the real jugaad-data code against a fake NSE session.
"""

from datetime import date
from types import SimpleNamespace

import pytest
import requests

from services.nse import nse_bhavcopy_service as service

EQUITY = "yahoo_india_equity"
COLUMNS = "ttl_trd_qnty, turnover_lacs, no_of_trades, deliv_qty, deliv_per"
HEADER = (
    "SYMBOL, SERIES, DATE1, PREV_CLOSE, OPEN_PRICE, HIGH_PRICE, LOW_PRICE, LAST_PRICE, "
    "CLOSE_PRICE, AVG_PRICE, TTL_TRD_QNTY, TURNOVER_LACS, NO_OF_TRADES, DELIV_QTY, DELIV_PER"
)
MON, TUE, WED, THU = (date(2026, 12, day) for day in (21, 22, 23, 24))


def row(symbol, day, values="1000, 25.50, 40, 600, 60.00", series="EQ"):
    return f"{symbol}, {series}, {day:%d-%b-%Y}, 1, 1, 1, 1, 1, 1, 1, {values}"


def bhavcopy(day, *rows):
    return "\n".join([HEADER, *(rows or [row("AAA", day)])]) + "\n"


class FakeNse:
    """Stands in for the requests session inside jugaad-data."""

    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def get(self, url, timeout):
        assert timeout == service.REQUEST_TIMEOUT
        day = next(d for d in map(date.fromordinal, range(date(2019, 1, 1).toordinal(), 750_000))
                   if f"sec_bhavdata_full_{d:%d%m%Y}.csv" in url)
        self.asked.append(day)
        page = self.pages.get(day, 404)
        if isinstance(page, list):
            page = page.pop(0)
        if isinstance(page, Exception):
            raise page
        if isinstance(page, int):
            return SimpleNamespace(status_code=page, text="<html>error</html>")
        return SimpleNamespace(status_code=200, text=page)


@pytest.fixture
def nse(monkeypatch):
    from jugaad_data.nse import NSEArchives

    fake = FakeNse({})

    def archive():
        real = NSEArchives()
        real.timeout, real.s = service.REQUEST_TIMEOUT, fake
        return real

    monkeypatch.setattr(service, "_new_archive", archive)
    monkeypatch.setattr(service.time, "sleep", lambda _: None)
    return fake


@pytest.fixture
def download(monkeypatch, tmp_path, nse):
    """Run only the download step, with chosen traded dates and holidays."""

    def run(today, traded=(), holidays=()):
        monkeypatch.setattr(service, "_traded_dates", lambda start: set(traded))
        monkeypatch.setattr(service, "fetch_rows", lambda *_: [{"holiday_date": d} for d in holidays])
        result = service.BhavcopyResult()
        service.download_bhavcopies(result, tmp_path, today)
        return result

    return run


# ---------------------------------------------------------------- files

@pytest.mark.parametrize(("name", "expected"), [
    ("sec_bhavdata_full_30Sep2019bhav.csv", date(2019, 9, 30)),
    ("sec_bhavdata_full_24122026.csv", THU),
    ("sec_bhavdata_full_31Feb2020bhav.csv", None),
    ("sec_bhavdata_full_24122026 (1).csv", None),
    ("notes.csv", None),
])
def test_file_dates(tmp_path, name, expected):
    assert service.file_date(tmp_path / name) == expected


def test_values_series_and_blanks(tmp_path):
    path = tmp_path / "f.csv"
    path.write_text(bhavcopy(
        THU,
        row("AAA", THU, "9, 9, 9, 9, 9", "BL"),  # block deals are not the ordinary share
        row("AAA", THU, "1000, 25.50, 40, 600, 60.00"),
        row("BBB", THU, "500, 1.25, 7, -, -", "BE"),
        row("NA", THU, "5, , 1, , ", "SM"),
        row("BOND", THU, series="N1"),
    ))
    frame = service.read_bhavcopy(path, THU).set_index("symbol")
    assert set(frame.index) == {"AAA", "BBB", "NA"}
    values = list(service.BHAVCOPY_COLUMNS.values())
    assert frame.loc["AAA", values].tolist() == [1000, 25.5, 40, 600, 60.0]
    assert frame.loc["BBB", values].tolist() == [500, 1.25, 7, 0, 0]
    assert frame.loc["NA", values].tolist() == [5, 0, 1, 0, 0]


@pytest.mark.parametrize("text", ["", "<html>Not found</html>", HEADER, bhavcopy(WED)])
def test_error_pages_and_wrong_dates_are_rejected(tmp_path, text):
    path = tmp_path / "f.csv"
    path.write_text(text)
    with pytest.raises(service.InvalidBhavcopyError):
        service.read_bhavcopy(path, THU)


# ---------------------------------------------------------------- dates

def test_first_run_starts_when_the_archive_does(download, nse):
    nse.pages = {date(2019, 9, 30): bhavcopy(date(2019, 9, 30))}
    download(date(2019, 10, 3), holidays=[date(2019, 10, 2)])
    assert nse.asked == [date(2019, 9, 30), date(2019, 10, 1), date(2019, 10, 3)]


def test_next_run_continues_after_the_newest_file(download, nse, tmp_path):
    nse.pages = {d: bhavcopy(d) for d in (MON, TUE, WED, THU)}
    (tmp_path / "sec_bhavdata_full_21Dec2026bhav.csv").write_text(bhavcopy(MON))
    assert download(THU).downloaded == 3
    assert nse.asked == [TUE, WED, THU]
    assert download(THU).downloaded == 0 and len(nse.asked) == 3
    assert sorted(service.saved_files(tmp_path)) == [MON, TUE, WED, THU]


def test_a_damaged_newest_file_is_downloaded_again(download, nse, tmp_path):
    nse.pages = {TUE: bhavcopy(TUE)}
    (tmp_path / "sec_bhavdata_full_21Dec2026bhav.csv").write_text(bhavcopy(MON))
    damaged = tmp_path / "sec_bhavdata_full_22Dec2026bhav.csv"
    damaged.write_text("<html>")
    download(TUE)
    assert nse.asked == [TUE] and damaged.read_text() == bhavcopy(TUE)


def test_weekends_only_when_the_market_traded():
    saturday, sunday = date(2026, 12, 19), date(2026, 12, 20)
    days = service.dates_to_request(saturday, TUE, traded={saturday}, holidays={TUE})
    assert days == [saturday, MON] and sunday not in days
    # Muhurat trading: a listed holiday with traded prices.
    assert service.dates_to_request(TUE, TUE, traded={TUE}, holidays={TUE}) == [TUE]


# ---------------------------------------------------------------- failures

def test_404_is_skipped_and_nothing_is_saved_for_it(download, nse, tmp_path):
    nse.pages = {MON: bhavcopy(MON), WED: bhavcopy(WED)}
    (tmp_path / "sec_bhavdata_full_18Dec2026bhav.csv").write_text(bhavcopy(date(2026, 12, 18)))
    result = download(THU, traded=[MON, TUE, WED, THU])
    assert (result.downloaded, result.missing, result.failure) == (2, [TUE], "")
    assert [p.name for p in sorted(tmp_path.iterdir()) if p.name != "bhavcopy"] == [
        "sec_bhavdata_full_18Dec2026bhav.csv", "sec_bhavdata_full_21Dec2026bhav.csv",
        "sec_bhavdata_full_23Dec2026bhav.csv"]


@pytest.mark.parametrize(("page", "reason"), [
    (403, "HTTP 403"), (503, "HTTP 503"),
    (requests.ReadTimeout(), "timed out"), (requests.ConnectionError(), "ConnectionError"),
])
def test_connection_problems_stop_without_leaving_a_gap(download, nse, tmp_path, page, reason):
    (tmp_path / "sec_bhavdata_full_21Dec2026bhav.csv").write_text(bhavcopy(MON))
    nse.pages = {TUE: page, WED: bhavcopy(WED)}
    result = download(WED)
    assert reason in result.failure and "22 Dec 2026" in result.failure
    assert nse.asked == [TUE] * 3 and list(service.saved_files(tmp_path)) == [MON]
    nse.pages[TUE] = bhavcopy(TUE)
    assert download(WED).downloaded == 2


def test_a_short_outage_is_retried(download, nse, tmp_path):
    (tmp_path / "sec_bhavdata_full_21Dec2026bhav.csv").write_text(bhavcopy(MON))
    nse.pages = {TUE: [503, requests.ReadTimeout(), bhavcopy(TUE)]}
    assert download(TUE).downloaded == 1


def test_unusable_pages(download, nse, tmp_path):
    (tmp_path / "sec_bhavdata_full_18Dec2026bhav.csv").write_text(bhavcopy(date(2026, 12, 18)))
    nse.pages = {MON: "<html>", TUE: bhavcopy(TUE)}
    result = download(TUE)
    assert (result.downloaded, result.missing, result.failure) == (1, [MON], "")
    nse.pages = dict.fromkeys((WED, THU, date(2026, 12, 25), date(2026, 12, 28)), "<html>")
    assert "3 unusable files" in download(date(2026, 12, 28)).failure
    assert max(service.saved_files(tmp_path)) == TUE


# ---------------------------------------------------------------- database

def stored(db, symbol_id, prefix=EQUITY, timeframe="1d"):
    return dict(
        (r[0], tuple(r[1:])) for r in db(
            f"SELECT date, {COLUMNS} FROM {prefix}_price WHERE symbol_id = %s AND timeframe = %s",
            (symbol_id, timeframe)))


@pytest.fixture
def newest(tmp_path):
    (tmp_path / "sec_bhavdata_full_22Dec2026bhav.csv").write_text(bhavcopy(TUE))
    return tmp_path


def test_update_fills_only_matching_india_equity_rows(db, add_symbol, nse, newest):
    aaa = add_symbol(EQUITY, "AAA", bars=5)
    suffixed = add_symbol(EQUITY, "BBB.NS", bars=5)
    absent = add_symbol(EQUITY, "ZZZ", bars=5)
    other = add_symbol("yahoo_usa_equity", "AAA", bars=5)
    before = db(f"SELECT symbol_id, timeframe, date, open, high, low, close, adj_close, volume "
                f"FROM {EQUITY}_price ORDER BY 1, 2, 3")
    nse.pages = {
        WED: bhavcopy(WED, row("AAA", WED), row("BBB", WED, "500, 1.25, 7, -, -", "BE"), row("NEW", WED)),
        THU: bhavcopy(THU),
    }
    progress = []
    result = service.update_nse_bhavcopy(lambda *args: progress.append(args), newest, today=THU)
    assert (result.downloaded, result.files, result.matched, result.changed) == (2, 3, 4, 4)

    full = (1000, 25.5, 40, 600, 60.0)
    rows = stored(db, aaa)
    assert [rows[d] for d in (MON, TUE, WED, THU)] == [(0,) * 5, full, full, full]
    assert stored(db, suffixed)[WED] == (500, 1.25, 7, 0, 0)
    for symbol_id, prefix, timeframe in (
        (absent, EQUITY, "1d"), (other, "yahoo_usa_equity", "1d"), (aaa, EQUITY, "1wk"),
    ):
        assert set(stored(db, symbol_id, prefix, timeframe).values()) == {(0,) * 5}
    assert before == db(f"SELECT symbol_id, timeframe, date, open, high, low, close, adj_close, volume "
                        f"FROM {EQUITY}_price ORDER BY 1, 2, 3")  # nothing inserted or altered
    assert progress[0] == ("Downloading files", 1, 2) and progress[-1] == ("Updating prices", 3, 3)

    again = service.update_nse_bhavcopy(None, newest, today=THU)
    assert (again.downloaded, again.files, again.changed) == (0, 0, 0)


def test_price_rows_added_later_are_filled(db, add_symbol, nse, newest):
    add_symbol(EQUITY, "AAA", bars=5)
    service.update_nse_bhavcopy(None, newest, today=TUE)
    (newest / "sec_bhavdata_full_22Dec2026bhav.csv").write_text(
        bhavcopy(TUE, row("AAA", TUE), row("LATE", TUE)))
    late = add_symbol(EQUITY, "LATE", bars=5)
    assert service.update_nse_bhavcopy(None, newest, today=TUE).changed == 1
    assert stored(db, late)[TUE][0] == 1000


def test_yahoo_refresh_keeps_bhavcopy_values(db, add_symbol, daily_bars, nse, newest):
    from database.connection import get_db_connection_cm
    from database.query import upsert_frame

    aaa = add_symbol(EQUITY, "AAA", bars=5)
    service.update_nse_bhavcopy(None, newest, today=TUE)
    prices = daily_bars(5).assign(symbol_id=aaa, timeframe="1d", close=1.0)
    with get_db_connection_cm() as conn:
        upsert_frame(conn, f"{EQUITY}_price", prices, service.PRICE_KEY)
    assert stored(db, aaa)[TUE][0] == 1000


def test_saved_files_are_loaded_before_a_failure_is_reported(db, add_symbol, nse, newest):
    aaa = add_symbol(EQUITY, "AAA", bars=5)
    nse.pages = {WED: bhavcopy(WED), THU: 403}
    with pytest.raises(RuntimeError, match="HTTP 403.*1 new files were saved and 2 price rows"):
        service.update_nse_bhavcopy(None, newest, today=THU)
    assert stored(db, aaa)[WED][0] == 1000


def test_clear_errors_before_downloading(db, add_symbol, nse, newest):
    add_symbol(EQUITY, "AAA", bars=0)
    with pytest.raises(RuntimeError, match="Load Yahoo Finance prices first"):
        service.update_nse_bhavcopy(None, newest, today=TUE)
    db(f"ALTER TABLE {EQUITY}_price RENAME COLUMN deliv_per TO deliv_per_old")
    try:
        with pytest.raises(RuntimeError, match="has no deliv_per"):
            service.update_nse_bhavcopy(None, newest, today=TUE)
        assert nse.asked == []
    finally:
        db(f"ALTER TABLE {EQUITY}_price RENAME COLUMN deliv_per_old TO deliv_per")


# ---------------------------------------------------------------- symbol import

@pytest.fixture
def workbook(monkeypatch, tmp_path):
    """Write a symbol master with the given sheets and use it for the import."""
    import pandas as pd

    from services.symbol import symbol_service

    def write(sheets):
        path = tmp_path / "master.xlsx"
        with pd.ExcelWriter(path) as writer:
            for name, symbols in sheets.items():
                pd.DataFrame({
                    "symbol": symbols, "name": symbols, "series": "EQ", "exchange": "NSE",
                }).to_excel(writer, sheet_name=name, index=False)
        monkeypatch.setattr(symbol_service, "SYMBOLS_MASTER", path)
        return symbol_service.refresh_symbols

    return write


def test_importing_symbols_clears_the_files_and_the_next_update_starts_over(
    db, add_symbol, nse, workbook, bhavcopy_folder
):
    add_symbol(EQUITY, "AAA", bars=5)
    (bhavcopy_folder / "sec_bhavdata_full_22Dec2026bhav.csv").write_text(bhavcopy(TUE))
    (bhavcopy_folder / "notes.csv").write_text("mine")
    assert workbook({"YAHOO_INDIA_EQUITY": ["AAA", "BBB"]})() == 2
    assert db(f"SELECT COUNT(*) FROM {EQUITY}_price") == [(0,)]
    assert [p.name for p in bhavcopy_folder.iterdir()] == ["notes.csv"]
    assert service._start_date(bhavcopy_folder) == service.ARCHIVE_START


def test_files_are_kept_when_india_equity_is_not_imported(
    db, add_symbol, workbook, bhavcopy_folder, monkeypatch
):
    from services.symbol import symbol_service

    add_symbol(EQUITY, "AAA", bars=5)
    saved = bhavcopy_folder / "sec_bhavdata_full_22Dec2026bhav.csv"
    saved.write_text(bhavcopy(TUE))
    workbook({"YAHOO_USA_EQUITY": ["AAPL"]})()
    assert saved.exists()

    def fail(*_):
        raise ValueError("broken sheet")

    run = workbook({"YAHOO_INDIA_EQUITY": ["AAA"]})
    monkeypatch.setattr(symbol_service, "refresh_one_symbol_table", fail)
    with pytest.raises(ValueError, match="broken sheet"):
        run()
    assert saved.exists() and db(f"SELECT COUNT(*) FROM {EQUITY}_price")[0][0] > 0
