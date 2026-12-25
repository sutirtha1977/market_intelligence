"""Symbol master maintenance: workbook import and Yahoo company profiles."""

import math
import time

import pandas as pd
import yfinance as yf
from psycopg2 import sql

from config.db_config import (
    INDIA_EQUITY,
    SYMBOL_SHEET_COLUMNS,
    SYMBOL_SHEETS,
    asset_tables,
)
from config.logger import log
from config.paths import SYMBOLS_MASTER
from database.connection import get_db_connection_cm
from database.equity.symbols_info import SYMBOL_INFO_COLUMNS
from database.query import fetch_rows, upsert_frame
from services.nse.nse_bhavcopy_service import clear_bhavcopies

YAHOO_INFO_ASSETS = (INDIA_EQUITY,)
YAHOO_INFO_DELAY = 0.25  # seconds between requests
YAHOO_INFO_BATCH = 100  # profiles saved per transaction


# =========================================================
# PREPARE SYMBOL RECORDS
# =========================================================

def prepare_symbol_records(
    table_name: str,
    df: pd.DataFrame,
    columns: list[str],
) -> tuple[pd.DataFrame, list[str]]:
    """Validate a worksheet before any database change.

    Returns the cleaned rows and the columns that identify a symbol.
    """

    # Work on a copy; do not modify the original DataFrame.
    data = df.copy()

    # Normalize Excel column names.
    data.columns = [
        str(col).lower().strip()
        for col in data.columns
    ]

    if data.columns.duplicated().any():
        raise ValueError(
            f"Duplicate Excel column names found for {table_name}"
        )

    # Normalize configured columns.
    configured_columns = [
        col.lower().strip()
        for col in columns
    ]

    available_cols = [
        col for col in configured_columns
        if col in data.columns
    ]

    if not available_cols:
        raise ValueError(
            f"No matching columns found for {table_name}"
        )

    # Determine unique conflict key.
    if "symbol" in available_cols and "exchange" in available_cols:

        conflict_cols = ["symbol", "exchange"]

    elif "symbol" in available_cols:

        conflict_cols = ["symbol"]

    else:

        raise ValueError(
            f"Symbol conflict key missing for {table_name}"
        )

    # Select required columns.
    data = data[available_cols].copy()

    # Remove rows with missing conflict keys.
    if data[conflict_cols].isna().any().any():
        raise ValueError(
            f"Missing symbol conflict key values in {table_name}"
        )

    # Remove whitespace-only symbol and exchange values.
    for col in conflict_cols:
        data[col] = data[col].astype("string").str.strip()

        if data[col].isna().any() or data[col].eq("").any():
            raise ValueError(
                f"Empty {col} values found in {table_name}"
            )

    # Keep the last record for duplicate conflict keys.
    data = data.drop_duplicates(subset=conflict_cols, keep="last")

    if data.empty:
        raise ValueError(
            f"No valid symbol records found for {table_name}"
        )

    return data, conflict_cols


# =========================================================
# REFRESH SYMBOL TABLES
# =========================================================

def refresh_one_symbol_table(asset_key: str, df: pd.DataFrame, conn) -> int:
    """Import one worksheet in the caller's transaction.

    Prices, indicators and company profiles for the asset are cleared first,
    because they are rebuilt against the refreshed symbol list.
    """
    tables = asset_tables(asset_key)
    records, key = prepare_symbol_records(tables["symbol"], df, SYMBOL_SHEET_COLUMNS)
    dependents = [tables["price"], tables["indicator"], tables["info"]]
    with conn.cursor() as cur:
        cur.execute(
            sql.SQL("TRUNCATE TABLE {}").format(
                sql.SQL(", ").join(map(sql.Identifier, dependents))
            )
        )
    upsert_frame(conn, tables["symbol"], records, key)
    log(f"{tables['symbol']}: {len(records)} symbols | cleared {', '.join(dependents)}")
    return len(records)


def refresh_symbols() -> int:
    """Import every worksheet of the symbol master, all or nothing.

    WARNING: this clears stored prices, indicators and company profiles for
    each imported asset, and the downloaded bhavcopy files when India equity is
    imported. Callers must confirm with the user first.
    """
    log(f"Symbol refresh started | source={SYMBOLS_MASTER.name}")
    total = 0
    imported = set()
    with pd.ExcelFile(SYMBOLS_MASTER) as workbook, get_db_connection_cm() as conn:
        for sheet, asset_key in SYMBOL_SHEETS.items():
            if sheet not in workbook.sheet_names:
                log(f"Worksheet {sheet} not found; existing data kept", "warning")
                continue
            df = workbook.parse(sheet)
            if df.empty:
                log(f"Worksheet {sheet} is empty; existing data kept", "warning")
                continue
            total += refresh_one_symbol_table(asset_key, df, conn)
            imported.add(asset_key)
    # Only after the commit: a failed import keeps both the prices and the files.
    if INDIA_EQUITY in imported:
        clear_bhavcopies()
    log(f"Symbol refresh completed | symbols={total}")
    return total


# =========================================================
# PREPARE YAHOO FINANCE TICKER
# =========================================================

def prepare_yahoo_ticker(
    symbol: str,
    exchange: str,
    symbol_table: str,
) -> str:

    symbol = str(symbol).strip().upper()
    exchange = str(exchange or "").strip().upper()

    if symbol.startswith("^"):
        return symbol

    if symbol.endswith((".NS", ".BO")):
        return symbol

    if symbol_table == "yahoo_india_equity_symbols":

        if "BSE" in exchange or "BOMBAY" in exchange:
            return f"{symbol}.BO"

        return f"{symbol}.NS"

    # Index symbols should already be in Yahoo format.
    return symbol


# =========================================================
# NORMALIZE YAHOO FINANCE VALUES
# =========================================================

def normalize_yahoo_info_value(
    column: str,
    value,
):

    if value is None:
        return None

    try:

        if pd.isna(value):
            return None

    except (TypeError, ValueError):
        pass

    data_type = SYMBOL_INFO_COLUMNS[column]

    try:

        if data_type == "TEXT":

            return str(value).strip() or None

        if data_type == "BIGINT":

            return int(value)

        if data_type == "DOUBLE PRECISION":

            number = float(value)

            if not math.isfinite(number):
                return None

            return number

    except (ValueError, TypeError, OverflowError):

        return None

    return None


# =========================================================
# FETCH INDIVIDUAL SYMBOL INFO
# =========================================================

def fetch_one_symbol_info(
    symbol: str,
    exchange: str,
    symbol_table: str,
):

    ticker = prepare_yahoo_ticker(
        symbol=symbol,
        exchange=exchange,
        symbol_table=symbol_table,
    )

    try:

        info = yf.Ticker(ticker).info

        if not isinstance(info, dict) or not info:
            return None

        record = {
            column: normalize_yahoo_info_value(
                column=column,
                value=info.get(column),
            )
            for column in SYMBOL_INFO_COLUMNS
        }

        if not any(
            value is not None
            for value in record.values()
        ):
            return None

        return record

    except Exception as e:

        log(
            f"⚠️ Yahoo Finance fetch failed | "
            f"{ticker}: {e}"
        )

        return None


# =========================================================
# REFRESH COMPANY PROFILES
# =========================================================

def _save_profiles(asset_key: str, records: list[dict]) -> None:
    """Upsert profiles; values Yahoo did not return keep their stored value."""
    if not records:
        return
    table = asset_tables(asset_key)["info"]
    frame = pd.DataFrame(records)
    for column, kind in SYMBOL_INFO_COLUMNS.items():
        if kind == "BIGINT":
            # object dtype keeps large integers exact alongside missing values
            frame[column] = frame[column].astype(object)
    stored = fetch_rows(
        sql.SQL("SELECT * FROM {} WHERE symbol_id = ANY(%s)").format(sql.Identifier(table)),
        (frame["symbol_id"].tolist(),),
    )
    previous = {row["symbol_id"]: row for row in stored}
    merged = [
        {
            name: previous.get(record["symbol_id"], {}).get(name) if value is None else value
            for name, value in record.items()
        }
        for record in records
    ]
    with get_db_connection_cm() as conn:
        upsert_frame(conn, table, pd.DataFrame(merged, dtype=object), ["symbol_id"])


def refresh_one_symbol_info_table(asset_key: str) -> dict[str, int]:
    """Fetch profiles for all active symbols, saving as it goes."""
    symbol_table = asset_tables(asset_key)["symbol"]
    symbols = fetch_rows(
        f"""
        SELECT symbol_id, symbol, exchange
        FROM {symbol_table}
        WHERE is_active = TRUE
        ORDER BY symbol_id
        """
    )
    stats = {"total": len(symbols), "success": 0, "failed": 0}
    pending: list[dict] = []
    for row in symbols:
        info = fetch_one_symbol_info(row["symbol"], row["exchange"], symbol_table)
        if info is None:
            stats["failed"] += 1
        else:
            stats["success"] += 1
            pending.append({"symbol_id": row["symbol_id"], **info})
        if len(pending) >= YAHOO_INFO_BATCH:
            _save_profiles(asset_key, pending)
            pending = []
            log(f"Yahoo profiles saved | {stats['success']}/{stats['total']}")
        time.sleep(YAHOO_INFO_DELAY)
    _save_profiles(asset_key, pending)
    log(f"Yahoo profiles completed | {asset_key} | {stats}")
    return stats


def refresh_yahoo_symbol_info() -> dict[str, int]:
    """Refresh company profiles. Symbols, prices and indicators are untouched."""
    totals = {"total": 0, "success": 0, "failed": 0}
    for asset_key in YAHOO_INFO_ASSETS:
        for name, count in refresh_one_symbol_info_table(asset_key).items():
            totals[name] += count
    if totals["total"] and not totals["success"]:
        raise RuntimeError("Yahoo Finance returned no company information")
    return totals
