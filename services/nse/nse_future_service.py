"""India equity futures universe, sourced from the NSE underlyings list."""

from io import StringIO

import pandas as pd
import requests

from config.db_config import INDIA_EQUITY, asset_tables
from config.logger import log
from database.connection import get_db_connection_cm

# =========================================================
# FETCH NSE F&O INDIVIDUAL SECURITIES
# =========================================================

def fetch_nse_fno_individual_securities() -> pd.DataFrame:

    url = (
        "https://www.nseindia.in/static/"
        "products-services/equity-derivatives-list-underlyings-information"
    )

    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "text/html,application/xhtml+xml",
        "Referer": "https://www.nseindia.in/",
    }

    try:

        log("Fetching NSE F&O individual securities")

        response = requests.get(
            url,
            headers=headers,
            timeout=30
        )

        response.raise_for_status()

        tables = pd.read_html(StringIO(response.text))

        # -------------------------------------------------
        # IDENTIFY INDIVIDUAL SECURITIES TABLE
        # -------------------------------------------------

        df = next(
            (
                table for table in tables
                if {"UNDERLYING", "SYMBOL"}.issubset(
                    {
                        str(col).strip().upper()
                        for col in table.columns
                    }
                )
            ),
            None
        )

        if df is None:
            raise ValueError(
                "NSE Individual Securities table not found."
            )

        # -------------------------------------------------
        # CLEAN DATA
        # -------------------------------------------------

        df.columns = [
            str(col).strip().upper()
            for col in df.columns
        ]

        df = df[["UNDERLYING", "SYMBOL"]].copy()

        for col in ["UNDERLYING", "SYMBOL"]:

            df[col] = (
                df[col]
                .astype("string")
                .str.strip()
                .str.replace(r"\s+", " ", regex=True)
                .str.upper()
            )

        # -------------------------------------------------
        # REMOVE NULL / EMPTY RECORDS
        # -------------------------------------------------

        df = df.dropna(
            subset=["UNDERLYING", "SYMBOL"]
        )

        df = df[
            (df["UNDERLYING"] != "") &
            (df["SYMBOL"] != "")
        ]

        # -------------------------------------------------
        # REMOVE NIFTY RECORDS
        # -------------------------------------------------

        df = df[
            ~df["UNDERLYING"].str.contains(
                "NIFTY",
                case=False,
                na=False
            ) &
            ~df["SYMBOL"].str.contains(
                "NIFTY",
                case=False,
                na=False
            )
        ]

        # -------------------------------------------------
        # REMOVE DUPLICATES AND SORT
        # -------------------------------------------------

        df = (
            df.drop_duplicates(subset=["SYMBOL"])
            .sort_values("SYMBOL")
            .reset_index(drop=True)
        )

        if df.empty:
            raise ValueError(
                "NSE F&O individual securities list is empty."
            )

        log(
            f"NSE F&O individual securities fetched: {len(df)}"
        )

        return df

    except Exception as e:

        log(f"Error fetching NSE F&O securities: {e}")
        raise


# =========================================================
# UPDATE INDIA EQUITY FUTURE FLAGS
# =========================================================

def update_india_equity_future_flags(df: pd.DataFrame) -> int:
    """Set is_future to match the NSE list. Returns the symbols flagged."""
    if df is None or df.empty or "SYMBOL" not in df.columns:
        raise ValueError("Invalid NSE F&O DataFrame. SYMBOL column required.")

    cleaned = df["SYMBOL"].dropna().astype(str).str.strip().str.upper()
    symbols = sorted(set(cleaned) - {"", "NAN"})
    if not symbols:
        raise ValueError("NSE F&O symbol list is empty. Database not updated.")

    table = asset_tables(INDIA_EQUITY)["symbol"]
    with get_db_connection_cm() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            UPDATE {table}
            SET is_future = (UPPER(TRIM(symbol)) = ANY(%(symbols)s))
            WHERE is_future IS DISTINCT FROM (UPPER(TRIM(symbol)) = ANY(%(symbols)s))
            """,
            {"symbols": symbols},
        )
        changed = cur.rowcount
        cur.execute(f"SELECT COUNT(*) FROM {table} WHERE is_future = TRUE")
        flagged = cur.fetchone()[0]
        if flagged == 0:
            # Raising rolls the reset back, keeping the previous flags.
            raise ValueError("No NSE F&O symbols matched the India equity universe.")
    log(f"Futures flags updated | flagged={flagged} | changed={changed}")
    return flagged


# =========================================================
# REFRESH INDIA EQUITY FUTURES
# =========================================================

def refresh_india_equity_futures() -> int:
    """Download the NSE underlyings list and update the stored flags."""
    return update_india_equity_future_flags(fetch_nse_fno_individual_securities())
