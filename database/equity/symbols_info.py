# database/equity/symbols_info.py
from psycopg2 import sql

from config.logger import log
from database.equity.symbols import SYMBOL_TABLES


# =========================================================
# SYMBOL INFO TABLE CONFIGURATION
# =========================================================

SYMBOL_INFO_COLUMNS = {

    "industry": "TEXT",
    "industryDisp": "TEXT",

    "sector": "TEXT",
    "sectorDisp": "TEXT",

    "longBusinessSummary": "TEXT",

    "beta": "DOUBLE PRECISION",

    "trailingPE": "DOUBLE PRECISION",
    "marketCap": "BIGINT",

    "fiftyTwoWeekLow": "DOUBLE PRECISION",
    "fiftyTwoWeekHigh": "DOUBLE PRECISION",

    "allTimeHigh": "DOUBLE PRECISION",
    "allTimeLow": "DOUBLE PRECISION",

    "floatShares": "BIGINT",
    "sharesOutstanding": "BIGINT",
    "impliedSharesOutstanding": "BIGINT",

    "bookValue": "DOUBLE PRECISION",
    "priceToBook": "DOUBLE PRECISION",
    "trailingEps": "DOUBLE PRECISION",
    "pegRatio": "DOUBLE PRECISION",

    "quickRatio": "DOUBLE PRECISION",
    "currentRatio": "DOUBLE PRECISION",
    "debtToEquity": "DOUBLE PRECISION",

    "revenuePerShare": "DOUBLE PRECISION",
    "returnOnEquity": "DOUBLE PRECISION",

    "freeCashflow": "BIGINT",
    "operatingCashflow": "BIGINT",

    "revenueGrowth": "DOUBLE PRECISION",

    "grossMargins": "DOUBLE PRECISION",
    "ebitdaMargins": "DOUBLE PRECISION",
    "operatingMargins": "DOUBLE PRECISION",
}


# =========================================================
# GET SYMBOL INFO TABLE NAME
# =========================================================

def get_symbol_info_table_name(symbol_table: str) -> str:

    return f"{symbol_table}_info"


# =========================================================
# CREATE / UPDATE INDIVIDUAL SYMBOL INFO TABLE
# =========================================================

def create_symbol_info_table(cur, symbol_table: str):

    info_table = get_symbol_info_table_name(symbol_table)

    table_id = sql.Identifier(info_table)
    symbol_table_id = sql.Identifier(symbol_table)

    constraint_id = sql.Identifier(
        f"fk_{info_table}_symbol"
    )

    try:

        log(f"📦 Creating symbol info table: {info_table}")

        # -------------------------------------------------
        # COLUMN DEFINITIONS
        # -------------------------------------------------

        column_definitions = [
            sql.SQL("{} {}").format(
                sql.Identifier(column),
                sql.SQL(data_type)
            )
            for column, data_type in SYMBOL_INFO_COLUMNS.items()
        ]

        # -------------------------------------------------
        # CREATE TABLE
        # -------------------------------------------------

        cur.execute(
            sql.SQL("""
                CREATE TABLE IF NOT EXISTS {} (

                    symbol_id INTEGER PRIMARY KEY,

                    {},

                    CONSTRAINT {}
                        FOREIGN KEY (symbol_id)
                        REFERENCES {} (symbol_id)
                        ON DELETE CASCADE
                );
            """).format(
                table_id,
                sql.SQL(", ").join(column_definitions),
                constraint_id,
                symbol_table_id
            )
        )

        # -------------------------------------------------
        # ADD MISSING COLUMNS
        # -------------------------------------------------

        alter_columns = [
            sql.SQL("ADD COLUMN IF NOT EXISTS {} {}").format(
                sql.Identifier(column),
                sql.SQL(data_type)
            )
            for column, data_type in SYMBOL_INFO_COLUMNS.items()
        ]

        cur.execute(
            sql.SQL("""
                ALTER TABLE {}
                {};
            """).format(
                table_id,
                sql.SQL(", ").join(alter_columns)
            )
        )

        # -------------------------------------------------
        # INDEX: INDUSTRY
        # -------------------------------------------------

        cur.execute(
            sql.SQL("""
                CREATE INDEX IF NOT EXISTS {}
                ON {} (industry);
            """).format(
                sql.Identifier(f"idx_{info_table}_industry"),
                table_id
            )
        )

        # -------------------------------------------------
        # INDEX: SECTOR
        # -------------------------------------------------

        cur.execute(
            sql.SQL("""
                CREATE INDEX IF NOT EXISTS {}
                ON {} (sector);
            """).format(
                sql.Identifier(f"idx_{info_table}_sector"),
                table_id
            )
        )

        log(f"✅ Symbol info table ready: {info_table}")

    except Exception as e:

        log(
            f"❌ Failed creating symbol info table "
            f"{info_table}: {e}"
        )
        raise


# =========================================================
# CREATE ALL SYMBOL INFO TABLES
# =========================================================

def create_symbol_info_tables(cur):

    try:

        log("========== SYMBOL INFO TABLE SETUP START ==========")

        for symbol_table in SYMBOL_TABLES:

            log(f"Processing symbol table: {symbol_table}")

            create_symbol_info_table(
                cur=cur,
                symbol_table=symbol_table
            )

        log("🚀 All symbol info tables created successfully")

    except Exception as e:

        log(f"🔥 ERROR in create_symbol_info_tables: {e}")
        raise
