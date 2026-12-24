"""NSE index ingestion: constituents, daily prices, weekly/monthly bars, SRT."""

import json
import re
from collections.abc import Callable
from datetime import date, timedelta
from io import StringIO

import pandas as pd
import requests

from config.constants import (
    NIFTY_INDEX_URLS,
    NSE_DAILY_URL,
    NSE_IDX_API_URL,
    NSE_IDX_CONS_HEADERS,
    NSE_IDX_HEADERS,
)
from config.db_config import ASSET_TABLE_CONFIG, INDIA_EQUITY, NSE_INDEX, asset_tables
from config.logger import log
from database.connection import get_db_connection_cm
from database.query import fetch_frame, fetch_rows, upsert_frame

ProgressCallback = Callable[[str, int, int], None]

TABLES = ASSET_TABLE_CONFIG[NSE_INDEX]
TIMEFRAME = "1d"
FALLBACK_START_DATE = date(2018, 1, 1)
START_DATE = "01-Jan-2000"
END_DATE = "31-Dec-2017"
SMA_PERIOD = 124
PRICE_KEY = ["symbol_id", "timeframe", "date"]
OHLC = ["open", "high", "low", "close"]


# ---------------------------------------------------------------- constituents

def upsert_nifty_index_constituents() -> int:
    """Load current members of every configured index. Returns new links added."""
    log("NSE index constituents update started")
    index_ids = {
        row["name"]: row["symbol_id"]
        for row in fetch_rows(
            f"SELECT symbol_id, name FROM {TABLES['symbol']} "
            "WHERE UPPER(symbol) <> 'INDIA VIX'"
        )
    }
    stock_ids = {
        row["symbol"]: row["symbol_id"]
        for row in fetch_rows(
            f"SELECT symbol_id, symbol FROM {asset_tables(INDIA_EQUITY)['symbol']} "
            "ORDER BY symbol_id DESC"  # the lowest id wins for a repeated symbol
        )
    }

    links: list[tuple[int, int]] = []
    failed: list[str] = []
    with requests.Session() as session:
        for index_name, url in NIFTY_INDEX_URLS.items():
            if index_name not in index_ids:
                log(f"Index not found in database: {index_name}", "warning")
                continue
            try:
                response = session.get(url, headers=NSE_IDX_CONS_HEADERS, timeout=15)
                response.raise_for_status()
                members = pd.read_csv(
                    StringIO(response.content.decode("utf-8", errors="ignore"))
                )["Symbol"]
            except (requests.RequestException, ValueError, KeyError) as exc:
                log(f"Constituents unavailable for {index_name}: {exc}", "warning")
                failed.append(index_name)
                continue

            symbols = members.dropna().astype(str).str.strip().unique()
            unknown = sorted(s for s in symbols if s not in stock_ids)
            links += [
                (index_ids[index_name], stock_ids[s]) for s in symbols if s in stock_ids
            ]
            if unknown:
                log(f"{index_name}: skipped {len(unknown)} unknown symbols: "
                    f"{', '.join(unknown)}")

    if not links:
        raise RuntimeError("No index constituents could be downloaded from NSE")

    frame = pd.DataFrame(links, columns=["index_id", "symbol_id"]).drop_duplicates()
    with get_db_connection_cm() as conn:
        added = upsert_frame(
            conn, TABLES["constituents"], frame, ["index_id", "symbol_id"], update=()
        )
    log(f"NSE index constituents updated | links={len(frame)} | new={added}")
    if failed:
        raise RuntimeError(
            f"Saved the available indices, but {len(failed)} could not be "
            f"downloaded: {', '.join(failed)}"
        )
    return added


# ---------------------------------------------------------------- history

def _parse_history_payload(payload) -> list[dict]:
    """NSE returns a list, a JSON string, or concatenated JSON objects."""
    raw = payload.get("d", "") if isinstance(payload, dict) else payload
    if isinstance(raw, str):
        raw = raw.strip()
        if not raw:
            return []
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            raw = json.loads("[" + re.sub(r"}\s*{", "},{", raw) + "]")
    if not isinstance(raw, list):
        raise ValueError(f"Unexpected NSE response format: {type(raw).__name__}")
    return raw


def _history_frame(records: list[dict], symbol_id: int) -> pd.DataFrame:
    """Normalize one index's API records to price-table columns."""
    frame = pd.DataFrame(records)
    source = {"HistoricalDate": "date", **{c.upper(): c for c in OHLC}}
    missing = [column for column in source if column not in frame.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    frame = frame[list(source)].rename(columns=source)
    frame["date"] = pd.to_datetime(frame["date"], format="%d %b %Y", errors="coerce")
    frame[OHLC] = frame[OHLC].apply(pd.to_numeric, errors="coerce")
    frame = (
        frame.dropna()
        .loc[lambda f: f["date"] <= pd.Timestamp(END_DATE)]
        .sort_values("date")
        .drop_duplicates("date", keep="last")
    )
    frame["adj_close"] = frame["close"]
    frame["volume"] = 0  # NSE index history has no volume
    frame["pct_price_change"] = (
        frame["close"].pct_change()
        .replace([float("inf"), float("-inf")], 0.0)
        .fillna(0.0).mul(100).round(2)
    )
    return frame.assign(symbol_id=symbol_id, timeframe=TIMEFRAME)


def upsert_nse_index_history() -> None:
    """Backfill daily history up to END_DATE. Each index commits on its own."""
    indices = fetch_rows(
        f"SELECT symbol_id, symbol FROM {TABLES['symbol']} WHERE is_active = TRUE"
    )
    log(f"NSE index history backfill started | indices={len(indices)}")
    failed: list[str] = []
    with requests.Session() as session:
        for position, row in enumerate(indices, start=1):
            symbol = row["symbol"]
            request = {
                "name": symbol, "startDate": START_DATE,
                "endDate": END_DATE, "indexName": symbol,
            }
            try:
                response = session.post(
                    NSE_IDX_API_URL,
                    headers=NSE_IDX_HEADERS,
                    json={"cinfo": str(request)},
                    timeout=30,
                )
                response.raise_for_status()
                records = _parse_history_payload(response.json())
                if not records:
                    log(f"No history returned for {symbol}")
                    continue
                frame = _history_frame(records, row["symbol_id"])
                with get_db_connection_cm() as conn:
                    upsert_frame(conn, TABLES["price"], frame, PRICE_KEY)
                log(f"[{position}/{len(indices)}] {symbol}: {len(frame)} rows")
            except Exception as exc:
                log(f"History failed for {symbol}: {type(exc).__name__}: {exc}", "error")
                failed.append(symbol)
    if failed:
        raise RuntimeError(
            f"History failed for {len(failed)} of {len(indices)} indices: "
            f"{', '.join(failed)}"
        )
    log("NSE index history backfill completed")


# ---------------------------------------------------------------- daily update

DAILY_COLUMNS = {
    "Open Index Value": "open",
    "High Index Value": "high",
    "Low Index Value": "low",
    "Closing Index Value": "close",
    "Volume": "volume",
    "Change(%)": "pct_price_change",
}


def _daily_frame(csv_text: str, symbol_ids: dict[str, int]) -> tuple[pd.DataFrame, set[str]]:
    """Parse one daily snapshot. Returns price rows and unmatched index names."""
    raw = pd.read_csv(StringIO(csv_text)).rename(columns=str.strip)
    raw["date"] = pd.to_datetime(raw["Index Date"], dayfirst=True, errors="coerce")
    raw = raw[raw["date"].notna()]
    names = raw["Index Name"].astype(str).str.strip().str.upper()

    frame = raw[["date", *DAILY_COLUMNS]].rename(columns=DAILY_COLUMNS)
    numeric = list(DAILY_COLUMNS.values())
    frame[numeric] = (
        frame[numeric].apply(pd.to_numeric, errors="coerce").fillna(0).round(2)
    )
    frame["volume"] = frame["volume"].round().astype("int64")
    frame["adj_close"] = frame["close"]
    frame["timeframe"] = TIMEFRAME
    frame["symbol_id"] = names.map(symbol_ids)

    matched = frame["symbol_id"].notna()
    frame = frame[matched].astype({"symbol_id": "int64"})
    return frame.drop_duplicates(PRICE_KEY, keep="last"), set(names[~matched])


def upsert_nse_index_incremental() -> int:
    """Append daily snapshots published since the last stored date.

    The next run resumes after the newest stored date, so a failed download
    must stop the run: storing later days would leave a permanent gap.
    """
    latest = fetch_rows(
        f"SELECT MAX(date) AS latest FROM {TABLES['price']} WHERE timeframe = %s",
        (TIMEFRAME,),
    )[0]["latest"]
    current = latest + timedelta(days=1) if latest else FALLBACK_START_DATE
    today = date.today()
    if current > today:
        log(f"NSE index prices already up to date | latest={latest}")
        return 0
    log(f"NSE index sync window | {current} to {today}")

    symbol_ids = {
        row["name"].strip().upper(): row["symbol_id"]
        for row in fetch_rows(f"SELECT symbol_id, name FROM {TABLES['symbol']}")
        if row["name"]
    }
    frames: list[pd.DataFrame] = []
    skipped: set[str] = set()
    failure: str | None = None
    with requests.Session() as session:
        while current <= today:
            url = NSE_DAILY_URL.format(date=current.strftime("%d%m%Y"))
            try:
                response = session.get(url, headers=NSE_IDX_CONS_HEADERS, timeout=30)
            except requests.RequestException as exc:
                failure = f"{current:%d %b %Y}: {exc}"
                break
            text = response.content.decode("utf-8", errors="ignore")
            if response.status_code != 200 or "Index Name" not in text:
                # Weekends, holidays and unpublished days have no snapshot.
                log(f"No index snapshot for {current} (HTTP {response.status_code})")
            else:
                frame, unmatched = _daily_frame(text, symbol_ids)
                frames.append(frame)
                skipped |= unmatched
            current += timedelta(days=1)

    stored = 0
    if frames:
        prices = pd.concat(frames, ignore_index=True)
        prices = prices.drop_duplicates(PRICE_KEY, keep="last")
        with get_db_connection_cm() as conn:
            upsert_frame(conn, TABLES["price"], prices, PRICE_KEY)
        stored = len(prices)
    log(f"NSE index prices updated | rows={stored}")
    if skipped:
        log(f"Skipped {len(skipped)} unknown index names: {', '.join(sorted(skipped))}")
    if failure:
        raise RuntimeError(
            f"Stopped at {failure}. Earlier days were saved; run again to continue."
        )
    return stored


# ---------------------------------------------------------------- SRT

def calculate_srt(prices: pd.DataFrame) -> pd.DataFrame:
    """SRT = close / SMA(124) per symbol. Expects symbol_id, date, close."""
    prices = prices.sort_values(["symbol_id", "date"], ignore_index=True)
    average = (
        prices.groupby("symbol_id", sort=False)["close"]
        .rolling(SMA_PERIOD).mean()
        .reset_index(level=0, drop=True)
    )
    result = pd.DataFrame({
        "index_id": prices["symbol_id"],
        "timeframe": TIMEFRAME,
        "date": prices["date"],
        "srt": (prices["close"] / average).round(2),
    })
    return result.dropna(subset=["srt"])


def update_nse_index_srt() -> int:
    """Recompute daily SRT for all active indices. Returns rows changed."""
    prices = fetch_frame(
        f"""
        SELECT p.symbol_id, p.date, p.close
        FROM {TABLES["price"]} p
        JOIN {TABLES["symbol"]} s ON s.symbol_id = p.symbol_id
        WHERE s.is_active = TRUE
          AND UPPER(s.symbol) <> 'INDIA VIX'
          AND p.timeframe = %(timeframe)s
        """,
        {"timeframe": TIMEFRAME},
    )
    if prices.empty:
        log("No daily index prices found; SRT not updated", "warning")
        return 0
    srt = calculate_srt(prices)
    with get_db_connection_cm() as conn:
        changed = upsert_frame(
            conn, TABLES["srt"], srt, ["index_id", "timeframe", "date"]
        )
    log(f"SRT updated | rows={len(srt)} | changed={changed}")
    return changed


# ---------------------------------------------------------------- weekly / monthly

# timeframe -> date_trunc unit. Weeks start on Monday, as Yahoo's do.
AGGREGATES = {"1wk": "week", "1mo": "month"}


def upsert_weekly_monthly_ohlc(
    price_table: str,
    progress_callback: ProgressCallback | None = None,
) -> int:
    """Aggregate daily bars into weekly and monthly bars inside PostgreSQL."""
    changed = 0
    with get_db_connection_cm() as conn, conn.cursor() as cur:
        for step, (timeframe, unit) in enumerate(AGGREGATES.items(), start=1):
            cur.execute(
                f"""
                INSERT INTO {price_table} AS t
                    (symbol_id, timeframe, date, open, high, low, close, volume)
                SELECT symbol_id, %s, DATE_TRUNC(%s, date)::date,
                       (ARRAY_AGG(open ORDER BY date))[1], MAX(high), MIN(low),
                       (ARRAY_AGG(close ORDER BY date DESC))[1],
                       COALESCE(SUM(volume), 0)
                FROM {price_table}
                WHERE timeframe = '1d'
                GROUP BY symbol_id, DATE_TRUNC(%s, date)
                ON CONFLICT (symbol_id, timeframe, date) DO UPDATE SET
                    open = EXCLUDED.open, high = EXCLUDED.high, low = EXCLUDED.low,
                    close = EXCLUDED.close, volume = EXCLUDED.volume
                WHERE (t.open, t.high, t.low, t.close, t.volume)
                    IS DISTINCT FROM
                      (EXCLUDED.open, EXCLUDED.high, EXCLUDED.low,
                       EXCLUDED.close, EXCLUDED.volume)
                """,
                (timeframe, unit, unit),
            )
            changed += cur.rowcount
            if progress_callback:
                progress_callback("OHLC aggregation", step, len(AGGREGATES))
    log(f"Weekly/monthly bars updated | table={price_table} | changed={changed}")
    return changed


def update_pct_price_change(price_table: str) -> int:
    """Recompute period-over-period change for weekly and monthly bars."""
    with get_db_connection_cm() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            WITH changes AS (
                SELECT symbol_id, timeframe, date,
                       COALESCE(ROUND(
                           (close::numeric - prev::numeric)
                           / NULLIF(prev::numeric, 0) * 100, 2
                       ), 0)::double precision AS pct
                FROM (
                    SELECT symbol_id, timeframe, date, close,
                           LAG(close) OVER (
                               PARTITION BY symbol_id, timeframe ORDER BY date
                           ) AS prev
                    FROM {price_table}
                    WHERE timeframe IN ('1wk', '1mo')
                ) bars
            )
            UPDATE {price_table} t
            SET pct_price_change = c.pct
            FROM changes c
            WHERE t.symbol_id = c.symbol_id
              AND t.timeframe = c.timeframe
              AND t.date = c.date
              AND t.pct_price_change IS DISTINCT FROM c.pct
            """
        )
        changed = cur.rowcount
    log(f"Price changes updated | table={price_table} | changed={changed}")
    return changed


def update_weekly_monthly_for_all_symbols(
    asset_type: str,
    progress_callback: ProgressCallback | None = None,
) -> None:
    """Rebuild weekly/monthly bars, then their percentage changes."""
    price_table = asset_tables(asset_type)["price"]
    upsert_weekly_monthly_ohlc(price_table, progress_callback)
    if progress_callback:
        progress_callback("Price changes", 0, 1)
    update_pct_price_change(price_table)
    if progress_callback:
        progress_callback("Price changes", 1, 1)
