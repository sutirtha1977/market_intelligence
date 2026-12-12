
from psycopg2 import sql

from config.logger import log


# =========================================================
# SYMBOL INFO TABLE CONFIGURATION
# =========================================================

SYMBOL_INFO_TABLE = "yahoo_india_equity_symbols_info"
SYMBOL_TABLE = "yahoo_india_equity_symbols"


# =========================================================
# COLUMN CONFIGURATION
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
# CREATE / UPDATE SYMBOL INFO TABLE
# =========================================================

def create_symbol_info_table(cur):

    table_id = sql.Identifier(SYMBOL_INFO_TABLE)
    symbol_table_id = sql.Identifier(SYMBOL_TABLE)

    constraint_id = sql.Identifier(
        f"fk_{SYMBOL_INFO_TABLE}_symbol"
    )

    try:

        log(
            f"📦 Creating symbol info table: {SYMBOL_INFO_TABLE}"
        )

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
                sql.Identifier(
                    f"idx_{SYMBOL_INFO_TABLE}_industry"
                ),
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
                sql.Identifier(
                    f"idx_{SYMBOL_INFO_TABLE}_sector"
                ),
                table_id
            )
        )

        log(
            f"✅ Symbol info table ready: {SYMBOL_INFO_TABLE}"
        )

    except Exception as e:

        log(f"❌ Failed creating symbol info table: {e}")
        raise


# =========================================================
# CREATE ALL SYMBOL INFO TABLES
# =========================================================

def create_symbol_info_tables(cur):

    try:

        log("========== SYMBOL INFO TABLE SETUP START ==========")

        create_symbol_info_table(cur)

        log("🚀 All symbol info tables created successfully")

    except Exception as e:

        log(f"🔥 ERROR in create_symbol_info_tables: {e}")
        raise
