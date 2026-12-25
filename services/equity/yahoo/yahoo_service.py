"""Download Yahoo Finance prices and store them."""

import traceback
from collections.abc import Callable

import pandas as pd
import yfinance as yf

from config.constants import FREQUENCIES
from config.db_config import asset_tables, stored_decimals
from config.logger import log
from database.connection import get_db_connection_cm
from database.query import fetch_rows, upsert_frame

YAHOO_BATCH_SIZE = 50

# Enable yfinance internal parallel downloads within each batch.
YAHOO_THREADS = True

# Yahoo column -> price-table column.
PRICE_COLUMNS = {
    "Date": "date",
    "Open": "open",
    "High": "high",
    "Low": "low",
    "Close": "close",
    "Adj Close": "adj_close",
    "Volume": "volume",
    "pct_price_change": "pct_price_change",
}


# --------------------------------------------------------------------------
def _fetch_symbols(symbol_table: str, symbols: str) -> list[tuple[int, str]]:
    """Active (symbol_id, symbol) pairs for "ALL" or a comma-separated list."""
    requested = [s.strip().upper() for s in (symbols or "ALL").split(",") if s.strip()]
    if not requested:
        return []
    everything = requested == ["ALL"]
    rows = fetch_rows(
        f"""
        SELECT symbol_id, symbol
        FROM {symbol_table}
        WHERE is_active = TRUE {"" if everything else "AND symbol = ANY(%(symbols)s)"}
        ORDER BY symbol_id
        """,
        None if everything else {"symbols": requested},
    )
    return [(row["symbol_id"], row["symbol"]) for row in rows]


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
    symbols: list[str],
    asset_type: str,
    timeframe: str,
    start_date: str
) -> dict[str, pd.DataFrame]:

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

                if not isinstance(symbol_df, pd.DataFrame):

                    log(
                        f"⚠️ SYMBOL DATA IS NOT A DATAFRAME | "
                        f"{original_symbol} | "
                        f"{timeframe}"
                    )

                    continue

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
                    ).round(stored_decimals(asset_type))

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
                # Percentage change based on closing price
                # ------------------------------------------------------
                symbol_df["pct_price_change"] = (
                    symbol_df["Close"]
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
def _price_frame(
    batch: list[tuple[int, str]],
    downloaded: dict[str, pd.DataFrame],
    timeframe: str,
) -> pd.DataFrame:
    """Combine a downloaded batch into price-table rows."""
    frames = [
        downloaded[symbol][list(PRICE_COLUMNS)]
        .rename(columns=PRICE_COLUMNS)
        .assign(symbol_id=symbol_id, timeframe=timeframe)
        for symbol_id, symbol in batch
        if symbol in downloaded
    ]
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True).drop_duplicates(
        ["symbol_id", "timeframe", "date"], keep="last"
    )


# --------------------------------------------------------------------------
def insert_yahoo_price_data(
    asset_type: str,
    symbols: str = "ALL",
    start_date: str = "1999-01-01",
    progress_callback: Callable[[str, int, int], None] | None = None,
    batch_size: int = YAHOO_BATCH_SIZE,
) -> list[str]:
    """Refresh stored prices and return the symbols that could not be updated.

    Every batch is written in its own short transaction: no connection is held
    while Yahoo responds, and a failed batch cannot undo earlier ones.
    """
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than zero")

    tables = asset_tables(asset_type)
    universe = _fetch_symbols(tables["symbol"], symbols)
    if not universe:
        raise ValueError(f"No active symbols match: {symbols}")
    log(
        f"Yahoo price update started | asset={asset_type} | "
        f"symbols={len(universe)} | from={start_date}"
    )

    failed: set[str] = set()
    for timeframe in FREQUENCIES:
        done = 0
        if progress_callback:
            progress_callback(timeframe, done, len(universe))
        for start in range(0, len(universe), batch_size):
            batch = universe[start:start + batch_size]
            names = [symbol for _, symbol in batch]
            downloaded = _download_symbols_data(names, asset_type, timeframe, start_date)
            failed.update(set(names) - set(downloaded))

            prices = _price_frame(batch, downloaded, timeframe)
            try:
                with get_db_connection_cm() as conn:
                    upsert_frame(
                        conn, tables["price"], prices, ["symbol_id", "timeframe", "date"]
                    )
            except Exception as exc:
                log(f"Saving prices failed | {timeframe} | {names}: {exc}", "error")
                failed.update(names)

            done += len(batch)
            if progress_callback:
                progress_callback(timeframe, done, len(universe))
    log(f"Yahoo price update finished | failed={len(failed)}")
    return sorted(failed)
