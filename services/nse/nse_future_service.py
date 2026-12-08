# services/nse/nse_future_service.py
import pandas as pd
import requests

from io import StringIO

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

def update_india_equity_future_flags(
    df: pd.DataFrame
) -> int:

    table = "yahoo_india_equity_symbols"

    try:

        log("========== INDIA EQUITY F&O UPDATE START ==========")

        # -------------------------------------------------
        # VALIDATE INPUT
        # -------------------------------------------------

        if (
            df is None
            or df.empty
            or "SYMBOL" not in df.columns
        ):
            raise ValueError(
                "Invalid NSE F&O DataFrame. SYMBOL column required."
            )

        symbols = (
            df["SYMBOL"]
            .dropna()
            .astype(str)
            .str.strip()
            .str.upper()
        )

        symbols = sorted({
            symbol
            for symbol in symbols
            if symbol and symbol != "NAN"
        })

        if not symbols:
            raise ValueError(
                "NSE F&O symbol list is empty. Database not updated."
            )

        log(f"NSE F&O symbols received: {len(symbols)}")

        # -------------------------------------------------
        # DATABASE UPDATE
        # -------------------------------------------------

        with get_db_connection_cm() as conn:

            with conn.cursor() as cur:

                # -----------------------------------------
                # STEP 1: RESET ALL EXISTING FUTURE FLAGS
                # -----------------------------------------

                cur.execute(f"""
                    UPDATE {table}
                    SET is_future = FALSE
                    WHERE is_future = TRUE;
                """)

                reset_count = cur.rowcount

                log(
                    f"Existing future flags reset: {reset_count}"
                )

                # -----------------------------------------
                # STEP 2: EXACT SYMBOL MATCHING
                # -----------------------------------------

                cur.execute(
                    """
                    UPDATE yahoo_india_equity_symbols
                    SET is_future = TRUE
                    WHERE UPPER(TRIM(symbol)) = ANY(%s);
                    """,
                    (symbols,)
                )

                updated_count = cur.rowcount

                # -----------------------------------------
                # VALIDATE MATCHES
                # -----------------------------------------

                if updated_count == 0:

                    raise ValueError(
                        "No NSE F&O symbols matched "
                        "yahoo_india_equity_symbols. "
                        "Transaction rolled back."
                    )

        # -------------------------------------------------
        # LOG RESULT
        # -------------------------------------------------

        log(f"Future flags reset: {reset_count}")
        log(f"Future flags updated: {updated_count}")

        log(
            "========== INDIA EQUITY F&O UPDATE COMPLETE =========="
        )

        return updated_count

    except Exception as e:

        log(f"Error updating India Equity F&O flags: {e}")
        raise


# =========================================================
# REFRESH INDIA EQUITY FUTURES
# =========================================================

def refresh_india_equity_futures() -> int:

    try:

        log("========== FUTURES REFRESH START ==========")

        # -------------------------------------------------
        # STEP 1: FETCH NSE F&O SECURITIES
        # -------------------------------------------------

        df = fetch_nse_fno_individual_securities()

        # -------------------------------------------------
        # STEP 2: UPDATE DATABASE FLAGS
        # -------------------------------------------------

        updated_count = update_india_equity_future_flags(df)

        # -------------------------------------------------
        # LOG RESULT
        # -------------------------------------------------

        log(
            f"India Equity Futures refresh successful: "
            f"{updated_count} symbols"
        )

        log("========== FUTURES REFRESH COMPLETE ==========")

        return updated_count

    except Exception as e:

        log(f"India Equity Futures refresh failed: {e}")
        raise
