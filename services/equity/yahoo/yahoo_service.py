
# services/equity/yahoo/yahoo_service.py

import yfinance as yf
import pandas as pd
from typing import Callable, Dict, List, Optional, Tuple
import traceback

from config.logger import log
from config.constants import FREQUENCIES
from config.db_config import ASSET_TABLE_CONFIG
from database.connection import get_db_connection_cm


# --------------------------------------------------------------------------
# CONFIGURATION
# --------------------------------------------------------------------------

YAHOO_BATCH_SIZE = 50

# Enable yfinance internal parallel downloads within each batch.
YAHOO_THREADS = True


# --------------------------------------------------------------------------
def _fetch_symbols_from_db(
    cur,
    symbol_table: str,
    symbols: str
) -> List[Tuple[int, str]]:

    log(
        f"▶ FETCH SYMBOLS START | "
        f"table={symbol_table} | symbols={symbols}"
    )

    try:
        query = f"""
            SELECT symbol_id, symbol
            FROM {symbol_table}
            WHERE is_active = TRUE
        """

        params = []

        requested_symbols = (
            symbols.strip().upper() if symbols else "ALL"
        )

        if requested_symbols != "ALL":

            symbol_list = [
                s.strip().upper()
                for s in requested_symbols.split(",")
                if s.strip()
            ]

            if not symbol_list:
                return []

            placeholders = ",".join(
                ["%s"] * len(symbol_list)
            )

            query += f" AND symbol IN ({placeholders})"

            params.extend(symbol_list)

        query += " ORDER BY symbol_id"

        cur.execute(query, params)

        rows = cur.fetchall()

        log(
            f"✅ FETCH SYMBOLS END | loaded={len(rows)}"
        )

        return rows

    except Exception:
        log(
            f"❌ FETCH SYMBOLS FAILED\n"
            f"{traceback.format_exc()}"
        )
        raise


# --------------------------------------------------------------------------
def _prepare_yahoo_symbol(
    symbol: str,
    asset_type: str
) -> str:

    symbol_clean = symbol.strip().upper()

    if (
        "india_equity" in asset_type
        and not symbol_clean.endswith(".NS")
    ):
        return f"{symbol_clean}.NS"

    return symbol_clean


# --------------------------------------------------------------------------
def _download_symbols_data(
    symbols: List[str],
    asset_type: str,
    timeframe: str,
    start_date: str
) -> Dict[str, pd.DataFrame]:

    """
    Download multiple Yahoo Finance symbols in one request.

    Returns:
        {
            original_symbol: dataframe,
            ...
        }
    """

    result = {}

    if not symbols:
        return result

    try:

        symbol_mapping = {
            _prepare_yahoo_symbol(symbol, asset_type): symbol
            for symbol in symbols
        }

        download_symbols = list(symbol_mapping.keys())

        end_date = (
            pd.Timestamp.today() + pd.Timedelta(days=1)
        ).strftime("%Y-%m-%d")

        log(
            f"▶ YAHOO BATCH DOWNLOAD START | "
            f"timeframe={timeframe} | "
            f"symbols={len(download_symbols)}"
        )

        batch_df = yf.download(
            tickers=download_symbols,
            start=start_date,
            end=end_date,
            interval=timeframe,
            auto_adjust=False,
            group_by="ticker",
            threads=YAHOO_THREADS,
            progress=False,
        )

        if batch_df is None or batch_df.empty:

            log(
                f"⚠️ EMPTY YAHOO BATCH | "
                f"timeframe={timeframe}"
            )

            return result

        # --------------------------------------------------------------
        # Extract individual symbol data from Yahoo MultiIndex columns
        # --------------------------------------------------------------

        for download_symbol, original_symbol in symbol_mapping.items():

            try:

                if isinstance(batch_df.columns, pd.MultiIndex):

                    level_0 = batch_df.columns.get_level_values(0)
                    level_1 = batch_df.columns.get_level_values(1)

                    if download_symbol in level_0:

                        symbol_df = batch_df[
                            download_symbol
                        ].copy()

                    elif download_symbol in level_1:

                        symbol_df = batch_df.xs(
                            download_symbol,
                            axis=1,
                            level=1
                        ).copy()

                    else:

                        log(
                            f"⚠️ SYMBOL NOT FOUND IN BATCH | "
                            f"{original_symbol} | "
                            f"{timeframe}"
                        )

                        continue

                else:

                    # Fallback for a single-level response.
                    if len(symbol_mapping) == 1:

                        symbol_df = batch_df.copy()

                    else:

                        continue

                # ------------------------------------------------------
                # Normalize dataframe columns
                # ------------------------------------------------------

                symbol_df.columns = [
                    str(col).strip()
                    for col in symbol_df.columns
                ]

                if symbol_df.empty:
                    continue

                # ------------------------------------------------------
                # Reset date index
                # ------------------------------------------------------

                symbol_df = symbol_df.reset_index()

                date_column = next(
                    (
                        col for col in symbol_df.columns
                        if str(col).lower() in ("date", "datetime")
                    ),
                    None
                )

                if date_column is None:

                    log(
                        f"⚠️ DATE COLUMN MISSING | "
                        f"{original_symbol}"
                    )

                    continue

                symbol_df.rename(
                    columns={date_column: "Date"},
                    inplace=True
                )

                # ------------------------------------------------------
                # Required price columns
                # ------------------------------------------------------

                required_columns = [
                    "Open",
                    "High",
                    "Low",
                    "Close",
                    "Volume"
                ]

                if not all(
                    col in symbol_df.columns
                    for col in required_columns
                ):

                    log(
                        f"⚠️ REQUIRED PRICE COLUMNS MISSING | "
                        f"{original_symbol} | "
                        f"{timeframe}"
                    )

                    continue

                # Adj Close fallback
                if "Adj Close" not in symbol_df.columns:

                    symbol_df["Adj Close"] = symbol_df["Close"]

                # ------------------------------------------------------
                # Date normalization
                # ------------------------------------------------------

                symbol_df["Date"] = pd.to_datetime(
                    symbol_df["Date"],
                    errors="coerce"
                )

                symbol_df = symbol_df[
                    symbol_df["Date"].notna()
                ]

                symbol_df = symbol_df.sort_values("Date")

                # Remove duplicate dates if returned by Yahoo.
                symbol_df = symbol_df.drop_duplicates(
                    subset=["Date"],
                    keep="last"
                )

                if symbol_df.empty:
                    continue

                symbol_df["Date"] = (
                    symbol_df["Date"].dt.strftime("%Y-%m-%d")
                )

                # ------------------------------------------------------
                # Numeric conversion
                # ------------------------------------------------------

                price_cols = [
                    "Open",
                    "High",
                    "Low",
                    "Close",
                    "Adj Close"
                ]

                for col in price_cols:

                    symbol_df[col] = pd.to_numeric(
                        symbol_df[col],
                        errors="coerce"
                    ).round(2)

                symbol_df["Volume"] = (
                    pd.to_numeric(
                        symbol_df["Volume"],
                        errors="coerce"
                    )
                    .fillna(0)
                    .astype("int64")
                )

                # Remove rows without valid OHLC data.
                symbol_df = symbol_df.dropna(
                    subset=[
                        "Open",
                        "High",
                        "Low",
                        "Close"
                    ]
                )

                if symbol_df.empty:
                    continue

                # ------------------------------------------------------
                # Adjusted price and percentage change
                # ------------------------------------------------------

                symbol_df["price_final"] = (
                    symbol_df["Adj Close"]
                )

                invalid_price = (
                    symbol_df["price_final"].isna()
                    | (symbol_df["price_final"] <= 0)
                )

                symbol_df.loc[
                    invalid_price,
                    "price_final"
                ] = symbol_df.loc[
                    invalid_price,
                    "Close"
                ]

                symbol_df["pct_price_change"] = (
                    symbol_df["price_final"]
                    .pct_change(fill_method=None)
                    .replace(
                        [float("inf"), float("-inf")],
                        0.0
                    )
                    .fillna(0.0)
                    .mul(100)
                    .round(2)
                )

                result[original_symbol] = symbol_df

            except Exception:

                log(
                    f"❌ SYMBOL EXTRACTION FAILED | "
                    f"{original_symbol} | "
                    f"{timeframe}\n"
                    f"{traceback.format_exc()}"
                )

        log(
            f"✅ YAHOO BATCH DOWNLOAD END | "
            f"timeframe={timeframe} | "
            f"requested={len(symbols)} | "
            f"received={len(result)}"
        )

        return result

    except Exception:

        log(
            f"❌ YAHOO BATCH DOWNLOAD FAILED | "
            f"timeframe={timeframe}\n"
            f"{traceback.format_exc()}"
        )

        return result


# --------------------------------------------------------------------------
def _build_rows(
    symbol_id: int,
    timeframe: str,
    df: pd.DataFrame
):

    try:

        values = df[
            [
                "Date",
                "Open",
                "High",
                "Low",
                "Close",
                "Adj Close",
                "Volume",
                "pct_price_change"
            ]
        ].itertuples(
            index=False,
            name=None
        )

        return [
            (symbol_id, timeframe, *row)
            for row in values
        ]

    except Exception:

        log(
            f"❌ BUILD ROWS FAILED | "
            f"symbol_id={symbol_id} | "
            f"tf={timeframe}\n"
            f"{traceback.format_exc()}"
        )

        raise


# --------------------------------------------------------------------------
def _build_batch_rows(
    symbol_rows: List[Tuple[int, str]],
    downloaded_data: Dict[str, pd.DataFrame],
    timeframe: str
) -> List[tuple]:

    """
    Combine all successfully downloaded symbol rows
    into one database batch.
    """

    batch_rows = []

    for symbol_id, symbol in symbol_rows:

        df = downloaded_data.get(symbol)

        if df is None or df.empty:
            continue

        rows = _build_rows(
            symbol_id,
            timeframe,
            df
        )

        batch_rows.extend(rows)

    return batch_rows


# --------------------------------------------------------------------------
def _upsert_rows(
    conn,
    price_table: str,
    rows: list,
    silent: bool = False
):

    if not rows:
        return

    if not silent:

        log(
            f"▶ UPSERT START | "
            f"table={price_table} | "
            f"rows={len(rows)}"
        )

    try:

        with conn.cursor() as cur:

            cur.execute(
                "SAVEPOINT yahoo_batch_upsert"
            )

            try:

                cur.executemany(
                    f"""
                    INSERT INTO {price_table} (
                        symbol_id,
                        timeframe,
                        date,
                        open,
                        high,
                        low,
                        close,
                        adj_close,
                        volume,
                        pct_price_change
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s
                    )

                    ON CONFLICT (
                        symbol_id,
                        timeframe,
                        date
                    )

                    DO UPDATE SET
                        open = EXCLUDED.open,
                        high = EXCLUDED.high,
                        low = EXCLUDED.low,
                        close = EXCLUDED.close,
                        adj_close = EXCLUDED.adj_close,
                        volume = EXCLUDED.volume,
                        pct_price_change =
                            EXCLUDED.pct_price_change
                    """,
                    rows
                )

            except Exception:

                cur.execute(
                    "ROLLBACK TO SAVEPOINT yahoo_batch_upsert"
                )

                cur.execute(
                    "RELEASE SAVEPOINT yahoo_batch_upsert"
                )

                raise

            else:

                cur.execute(
                    "RELEASE SAVEPOINT yahoo_batch_upsert"
                )

        if not silent:
            log("✅ UPSERT END")

    except Exception:

        log(
            f"❌ UPSERT FAILED | "
            f"table={price_table}\n"
            f"{traceback.format_exc()}"
        )

        raise


# --------------------------------------------------------------------------
def insert_yahoo_price_data(
    asset_type: str,
    symbols: str = "ALL",
    start_date: str = "1999-01-01",
    progress_callback: Optional[
        Callable[[str, int, int], None]
    ] = None,
    batch_size: int = YAHOO_BATCH_SIZE
) -> List[str]:

    log(
        f"✅ PIPELINE START | "
        f"asset_type={asset_type} | "
        f"symbols={symbols} | "
        f"batch_size={batch_size}"
    )

    failed_symbols: List[str] = []

    tables = ASSET_TABLE_CONFIG[asset_type]

    symbol_table = tables["symbol"]
    price_table = tables["price"]

    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")

    try:

        with get_db_connection_cm() as conn:

            # ----------------------------------------------------------
            # FETCH SYMBOLS
            # ----------------------------------------------------------

            with conn.cursor() as cur:

                symbol_rows = _fetch_symbols_from_db(
                    cur,
                    symbol_table,
                    symbols
                )

            total_symbols = len(symbol_rows)

            if not symbol_rows:

                log("⚠️ NO ACTIVE SYMBOLS FOUND")
                return []

            # ----------------------------------------------------------
            # PROCESS EACH TIMEFRAME
            # ----------------------------------------------------------

            for tf in FREQUENCIES:

                log(
                    f"▶ TIMEFRAME START | "
                    f"{tf} | "
                    f"symbols={total_symbols}"
                )

                if progress_callback:

                    progress_callback(
                        tf,
                        0,
                        total_symbols
                    )

                completed = 0

                # ------------------------------------------------------
                # SPLIT SYMBOLS INTO BATCHES
                # ------------------------------------------------------

                for batch_start in range(
                    0,
                    total_symbols,
                    batch_size
                ):

                    current_batch = symbol_rows[
                        batch_start:
                        batch_start + batch_size
                    ]

                    batch_number = (
                        batch_start // batch_size
                    ) + 1

                    total_batches = (
                        total_symbols + batch_size - 1
                    ) // batch_size

                    batch_symbols = [
                        symbol
                        for _, symbol in current_batch
                    ]

                    log(
                        f"▶ BATCH START | "
                        f"{batch_number}/{total_batches} | "
                        f"timeframe={tf} | "
                        f"symbols={len(current_batch)}"
                    )

                    # --------------------------------------------------
                    # DOWNLOAD BATCH
                    # --------------------------------------------------

                    downloaded_data = (
                        _download_symbols_data(
                            batch_symbols,
                            asset_type,
                            tf,
                            start_date
                        )
                    )

                    # --------------------------------------------------
                    # IDENTIFY FAILED SYMBOLS
                    # --------------------------------------------------

                    successful_symbols = set(
                        downloaded_data.keys()
                    )

                    batch_failed = [
                        symbol
                        for symbol in batch_symbols
                        if symbol not in successful_symbols
                    ]

                    failed_symbols.extend(batch_failed)

                    # --------------------------------------------------
                    # BUILD ALL DATABASE ROWS
                    # --------------------------------------------------

                    try:

                        batch_rows = _build_batch_rows(
                            current_batch,
                            downloaded_data,
                            tf
                        )

                        # ----------------------------------------------
                        # ONE UPSERT PER BATCH
                        # ----------------------------------------------

                        if batch_rows:

                            _upsert_rows(
                                conn,
                                price_table,
                                batch_rows,
                                silent=True
                            )

                            log(
                                f"✅ BATCH UPSERT COMPLETE | "
                                f"{batch_number}/{total_batches} | "
                                f"timeframe={tf} | "
                                f"symbols={len(downloaded_data)} | "
                                f"rows={len(batch_rows)}"
                            )

                    except Exception:

                        # If the database batch fails, mark all
                        # symbols in this batch as failed.
                        conn.rollback()

                        failed_symbols.extend(
                            batch_symbols
                        )

                        log(
                            f"❌ BATCH PROCESSING FAILED | "
                            f"{batch_number}/{total_batches} | "
                            f"timeframe={tf}\n"
                            f"{traceback.format_exc()}"
                        )

                    completed += len(current_batch)

                    if progress_callback:

                        progress_callback(
                            tf,
                            completed,
                            total_symbols
                        )

                # ------------------------------------------------------
                # COMMIT TIMEFRAME
                # ------------------------------------------------------

                conn.commit()

                log(
                    f"✅ TIMEFRAME END | "
                    f"{tf} | "
                    f"processed={completed}/{total_symbols}"
                )

    except Exception:

        log(
            f"❌ PIPELINE FAILED\n"
            f"{traceback.format_exc()}"
        )

    failed_symbols = sorted(
        set(failed_symbols)
    )

    log(
        f"✅ PIPELINE END | "
        f"failed={len(failed_symbols)}"
    )

    return failed_symbols


# --------------------------------------------------------------------------
