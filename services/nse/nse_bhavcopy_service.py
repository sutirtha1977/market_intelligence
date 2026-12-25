"""NSE security bhavcopy: download daily files and add delivery data to prices.

India equity only. Files come from jugaad-data's `full_bhavcopy_save`. That
function saves whatever NSE returns, including error pages, so each download
goes to a temporary folder and is checked before it is kept.
"""

import os
import re
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests

from config.db_config import ASSET_TABLE_CONFIG, INDIA_EQUITY, asset_tables
from config.logger import log
from config.paths import NSE_SEC_BHAVDATA_DIR
from database.connection import get_db_connection_cm
from database.query import fetch_frame, fetch_rows, upsert_frame
from services.market.session_service import IST

ProgressCallback = Callable[[str, int, int], None]

ARCHIVE_START = date(2019, 9, 30)  # NSE returns 404 for anything earlier
TIMEFRAME = "1d"
PRICE_KEY = ["symbol_id", "timeframe", "date"]
WHOLE_NUMBERS = ("ttl_trd_qnty", "no_of_trades", "deliv_qty")

# Bhavcopy column -> price column.
BHAVCOPY_COLUMNS = {
    "TTL_TRD_QNTY": "ttl_trd_qnty",
    "TURNOVER_LACS": "turnover_lacs",
    "NO_OF_TRADES": "no_of_trades",
    "DELIV_QTY": "deliv_qty",
    "DELIV_PER": "deliv_per",
}

# Ordinary share series, preferred first. Others under the same symbol are
# different securities or windows: block deals (BL), T+0 (T0), bonds (N1...).
EQUITY_SERIES = ("EQ", "BE", "BZ", "SM", "ST", "SZ")

REQUEST_TIMEOUT = 30  # seconds; the library's default of 4 is too short
REQUEST_PAUSE = 0.3  # seconds between files, to stay polite to NSE
RETRY_WAITS = (2, 5)  # seconds before the second and third attempts
MAX_BAD_IN_A_ROW = 3
FILES_PER_BATCH = 25  # one database transaction each

_MONTHS = {
    name: number for number, name in enumerate(
        ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"), 1)
}
# jugaad-data's name (30Sep2019bhav) or NSE's own (30092019).
_FILE_NAME = re.compile(r"sec_bhavdata_full_(\d{2})([A-Za-z]{3}|\d{2})(\d{4})(?:bhav)?\.csv", re.IGNORECASE)


class DownloadError(RuntimeError):
    """NSE could not be reached or refused the request."""


class InvalidBhavcopyError(ValueError):
    """The file is not a bhavcopy for the expected date."""


@dataclass
class BhavcopyResult:
    """What one update did."""

    new_dates: set[date] = field(default_factory=set)  # files downloaded in this run
    files: int = 0  # files loaded; the others had nothing left to fill
    matched: int = 0
    changed: int = 0
    missing: list[date] = field(default_factory=list)  # traded days without a usable file
    failure: str = ""

    @property
    def downloaded(self) -> int:
        """Files downloaded in this run."""
        return len(self.new_dates)


# ---------------------------------------------------------------- files

def file_date(path: Path) -> date | None:
    """Trading date in a bhavcopy file name, or None for any other file."""
    match = _FILE_NAME.fullmatch(path.name)
    if not match:
        return None
    day, month, year = match.groups()
    try:
        return date(int(year), _MONTHS.get(month.upper()) or int(month), int(day))
    except ValueError:
        return None


def saved_files(folder: Path) -> dict[date, Path]:
    """Bhavcopy files in the folder by trading date, oldest first."""
    dated = ((file_date(path), path) for path in sorted(folder.glob("*.csv")))
    return dict(sorted((day, path) for day, path in dated if day))


def clear_bhavcopies(folder: Path | None = None) -> int:
    """Delete the downloaded bhavcopy files. Other files in the folder are kept."""
    folder = folder or NSE_SEC_BHAVDATA_DIR
    files = [path for path in folder.glob("*.csv") if file_date(path)]
    for path in files:
        path.unlink()
    log(f"Bhavcopy files deleted | files={len(files)}")
    return len(files)


def read_bhavcopy(path: Path, day: date) -> pd.DataFrame:
    """Return symbol, date and the five price columns, one row per symbol.

    Blank and "-" values become 0, the price table's default. Raises
    InvalidBhavcopyError when the file is an error page or for another date.
    """
    try:
        raw = pd.read_csv(path, dtype=str, keep_default_na=False, encoding_errors="replace")
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise InvalidBhavcopyError(f"{path.name} is not a readable CSV") from exc
    raw.columns = raw.columns.str.strip().str.upper()
    missing = {"SYMBOL", "SERIES", "DATE1", *BHAVCOPY_COLUMNS} - set(raw.columns)
    if missing or raw.empty:
        raise InvalidBhavcopyError(f"{path.name} is not a bhavcopy file")
    raw = raw.fillna("").apply(lambda column: column.str.strip())
    dates = pd.to_datetime(raw["DATE1"], format="%d-%b-%Y", errors="coerce")
    if not (dates == pd.Timestamp(day)).all():
        raise InvalidBhavcopyError(f"{path.name} holds data for another date")

    rank = raw["SERIES"].str.upper().map({name: i for i, name in enumerate(EQUITY_SERIES)})
    raw = raw.assign(rank=rank).dropna(subset=["rank"]).sort_values("rank", kind="stable")
    raw["symbol"] = raw["SYMBOL"].str.upper()
    raw = raw.drop_duplicates("symbol")

    frame = raw[["symbol", *BHAVCOPY_COLUMNS]].rename(columns=BHAVCOPY_COLUMNS)
    for column in BHAVCOPY_COLUMNS.values():
        values = pd.to_numeric(frame[column].str.replace(",", ""), errors="coerce").fillna(0)
        frame[column] = values.round().astype("int64") if column in WHOLE_NUMBERS else values.astype(float)
    return frame.assign(date=day).reset_index(drop=True)


# ---------------------------------------------------------------- download

def _new_archive():
    """A jugaad-data client. Imported here so the app starts without the package."""
    try:
        from jugaad_data.nse import NSEArchives
    except ImportError as exc:
        raise RuntimeError(
            "The jugaad-data package is not installed. Run: pip install -r requirements.txt"
        ) from exc
    archive = NSEArchives()
    archive.timeout = REQUEST_TIMEOUT
    return archive


def _download(archive, day: date, folder: Path) -> bool:
    """Save one day's file. Returns False when NSE has none (HTTP 404)."""
    problem = ""
    for wait in (0, *RETRY_WAITS):
        time.sleep(wait)
        with tempfile.TemporaryDirectory(dir=folder, prefix=".download_") as temporary:
            try:
                saved = Path(archive.full_bhavcopy_save(day, temporary))
            except (requests.RequestException, UnboundLocalError) as exc:
                # After 2019 the library turns a read timeout into UnboundLocalError.
                timed_out = isinstance(exc, (requests.Timeout, UnboundLocalError))
                problem = "the request timed out" if timed_out else f"{type(exc).__name__}"
                continue
            status = archive.r.status_code  # the library ignores it
            if status == 404:
                return False
            if status != 200:
                problem = f"NSE answered HTTP {status}"
                continue
            read_bhavcopy(saved, day)
            os.replace(saved, folder / saved.name)  # never leaves a partial file
            return True
    raise DownloadError(problem)


def _traded_dates(start: date) -> set[date]:
    """Dates with traded India equity prices, including special weekend sessions."""
    rows = fetch_rows(
        f"""
        SELECT DISTINCT date FROM {asset_tables(INDIA_EQUITY)["price"]}
        WHERE timeframe = %s AND date >= %s AND volume > 0
        """,
        (TIMEFRAME, start),
    )
    return {row["date"] for row in rows}


def dates_to_request(start: date, end: date, traded: set[date], holidays: set[date]) -> list[date]:
    """Weekdays that are not holidays, plus any other date that has traded prices."""
    days = (start + timedelta(days=n) for n in range((end - start).days + 1))
    return [d for d in days if d in traded or (d.weekday() < 5 and d not in holidays)]


def _start_date(folder: Path) -> date:
    """The day after the newest valid file, or the start of the archive."""
    for day, path in reversed(saved_files(folder).items()):
        try:
            read_bhavcopy(path, day)
        except InvalidBhavcopyError as exc:
            log(f"Ignoring a damaged bhavcopy file: {exc}", "warning")
            continue
        return max(day + timedelta(days=1), ARCHIVE_START)
    return ARCHIVE_START


def download_bhavcopies(
    result: BhavcopyResult, folder: Path, today: date, progress: ProgressCallback | None = None
) -> None:
    """Download every file published since the newest one in the folder.

    The next run resumes after the newest file, so a connection problem must
    stop the run: skipping ahead would leave a permanent gap.
    """
    start = _start_date(folder)
    traded = _traded_dates(start)
    table = ASSET_TABLE_CONFIG["reference"]["nse_holidays"]
    holidays = {row["holiday_date"] for row in fetch_rows(f"SELECT holiday_date FROM {table}")}
    days = dates_to_request(start, today, traded, holidays)
    if not days:
        log(f"Bhavcopy files already up to date | next={start}")
        return
    log(f"Bhavcopy download started | {days[0]} to {days[-1]} | dates={len(days)}")

    archive, bad_in_a_row = _new_archive(), 0
    for number, day in enumerate(days, start=1):
        if progress:
            progress("Downloading files", number, len(days))
        try:
            found = _download(archive, day, folder)
        except DownloadError as exc:
            result.failure = f"Download stopped at {day:%d %b %Y}: {exc}."
            log(result.failure, "error")
            return
        except InvalidBhavcopyError as exc:
            log(f"Unusable bhavcopy for {day}: {exc}", "warning")
            result.missing.append(day)
            bad_in_a_row += 1
            if bad_in_a_row == MAX_BAD_IN_A_ROW:
                result.failure = (
                    f"Download stopped at {day:%d %b %Y}: "
                    f"NSE returned {bad_in_a_row} unusable files in a row."
                )
                log(result.failure, "error")
                return
            continue
        bad_in_a_row = 0
        if found:
            result.new_dates.add(day)
        else:
            log(f"No bhavcopy for {day} (HTTP 404)")
            if day in traded and day < today:  # today's may not be published yet
                result.missing.append(day)
        if number % 50 == 0:
            log(f"Bhavcopy download | {number}/{len(days)} dates | files={result.downloaded}")
        time.sleep(REQUEST_PAUSE)


# ---------------------------------------------------------------- database

def _require_columns(table: str) -> None:
    found = {
        row["column_name"] for row in fetch_rows(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = %s", (table,))
    }
    missing = [name for name in BHAVCOPY_COLUMNS.values() if name not in found]
    if missing:
        raise RuntimeError(
            f"{table} has no {', '.join(missing)}. Run Database > Schema > "
            "Create or update tables first."
        )


def _symbol_ids() -> pd.DataFrame:
    """NSE symbols with their ids. Yahoo's .NS suffix is not part of the NSE symbol."""
    symbols = fetch_frame(
        f"""
        SELECT symbol_id, REGEXP_REPLACE(UPPER(TRIM(symbol)), '\\.NS$', '') AS symbol
        FROM {asset_tables(INDIA_EQUITY)["symbol"]}
        WHERE symbol IS NOT NULL AND UPPER(TRIM(COALESCE(exchange, 'NSE'))) = 'NSE'
        ORDER BY symbol_id
        """
    )
    if symbols.empty:
        raise RuntimeError("No India equity symbols are stored. Import the symbol master first.")
    return symbols.drop_duplicates("symbol")


def _symbols_in(path: Path) -> set[str]:
    """Every symbol a file mentions. Far quicker than parsing it."""
    with path.open(encoding="utf-8", errors="replace") as lines:
        return {line.split(",", 1)[0].strip().upper() for line in lines}


def _files_to_load(
    batch: list[tuple[date, Path]], new_dates: set[date], table: str, symbols: pd.DataFrame
) -> list[tuple[date, Path]]:
    """New files, and older ones that mention a stock whose row is still empty."""
    empty = fetch_frame(
        f"SELECT symbol_id, date FROM {table} "
        "WHERE timeframe = %(timeframe)s AND date = ANY(%(dates)s) AND ttl_trd_qnty = 0",
        {"timeframe": TIMEFRAME, "dates": [day for day, _ in batch]},
    ).merge(symbols, on="symbol_id")
    waiting = empty.groupby("date")["symbol"].agg(set).to_dict()
    return [
        (day, path) for day, path in batch
        if day in new_dates or (day in waiting and waiting[day] & _symbols_in(path))
    ]


def update_prices(
    result: BhavcopyResult, folder: Path, progress: ProgressCallback | None = None
) -> None:
    """Copy the saved files into the daily price rows that already exist.

    Older files are checked on every run, so rows added later (new symbols, a
    re-import, late Yahoo prices) are filled too. No price row is ever created.
    """
    table = asset_tables(INDIA_EQUITY)["price"]
    symbols = _symbol_ids()
    files = list(saved_files(folder).items())
    log(f"Bhavcopy price update started | files={len(files)} | symbols={len(symbols)}")
    for first in range(0, len(files), FILES_PER_BATCH):
        frames = []
        batch = files[first:first + FILES_PER_BATCH]
        for day, path in _files_to_load(batch, result.new_dates, table, symbols):
            try:
                frames.append(read_bhavcopy(path, day))
            except InvalidBhavcopyError as exc:
                log(f"Skipped a damaged bhavcopy file: {exc}", "warning")
        if progress:
            progress("Updating prices", first + len(batch), len(files))
        if not frames:
            continue
        result.files += len(frames)
        rows = pd.concat(frames, ignore_index=True).merge(symbols, on="symbol")
        stored = fetch_frame(
            f"SELECT symbol_id, date FROM {table} WHERE timeframe = %(timeframe)s AND date = ANY(%(dates)s)",
            {"timeframe": TIMEFRAME, "dates": sorted(set(rows["date"]))},
        )
        rows = rows.merge(stored, on=["symbol_id", "date"]).assign(timeframe=TIMEFRAME)
        result.matched += len(rows)
        with get_db_connection_cm() as conn:
            result.changed += upsert_frame(
                conn, table, rows[[*PRICE_KEY, *BHAVCOPY_COLUMNS.values()]], PRICE_KEY
            )
    if files:
        day, path = files[-1]
        try:
            absent = sorted(set(symbols["symbol"]) - set(read_bhavcopy(path, day)["symbol"]))
            log(f"India equity symbols not in the {day} bhavcopy: {len(absent)} | {', '.join(absent[:50])}")
        except InvalidBhavcopyError:
            pass


# ---------------------------------------------------------------- entry point

def update_nse_bhavcopy(
    progress: ProgressCallback | None = None,
    folder: Path | None = None,
    today: date | None = None,
) -> BhavcopyResult:
    """Download new bhavcopy files and update India equity daily prices.

    Safe to repeat. If a download fails, the files already saved are still
    loaded before the error is raised.
    """
    table = asset_tables(INDIA_EQUITY)["price"]
    _require_columns(table)
    if not fetch_rows(
        f"SELECT 1 FROM {table} WHERE timeframe = %s AND date >= %s LIMIT 1", (TIMEFRAME, ARCHIVE_START)
    ):
        raise RuntimeError("No India equity daily prices are stored. Load Yahoo Finance prices first.")
    folder = folder or NSE_SEC_BHAVDATA_DIR
    folder.mkdir(parents=True, exist_ok=True)
    result = BhavcopyResult()
    download_bhavcopies(result, folder, today or datetime.now(IST).date(), progress)
    update_prices(result, folder, progress)

    log(
        f"Bhavcopy update finished | downloaded={result.downloaded} | files={result.files} | "
        f"matched={result.matched} | changed={result.changed} | missing={len(result.missing)}"
    )
    if result.missing:
        log(f"Traded days without a bhavcopy: {', '.join(map(str, result.missing))}", "warning")
    if result.failure:
        raise RuntimeError(
            f"{result.failure} {result.downloaded:,} new files were saved and "
            f"{result.changed:,} price rows updated. Run again to continue."
        )
    return result
