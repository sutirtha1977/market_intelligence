# database/equity/chart.py
"""Extra database tables used by the charting application.

Includes:
    - Chart watchlists
    - Chart watchlist items
    - Chart drawings
"""

from psycopg2 import sql

from config.logger import log
from config.constants import DEFAULT_WATCHLIST


# =========================================================
# CHART TABLE CONFIGURATION
# =========================================================

CHART_TABLES = [
    "chart_watchlists",
    "chart_watchlist_items",
    "chart_drawings",
]


# =========================================================
# CREATE / UPDATE CHART WATCHLIST TABLE
# =========================================================

def create_chart_watchlists_table(cur):

    table = "chart_watchlists"
    table_id = sql.Identifier(table)

    # -----------------------------------------------------
    # CREATE TABLE
    # -----------------------------------------------------

    cur.execute(
        sql.SQL("""
            CREATE TABLE IF NOT EXISTS {} (

                watchlist_id SERIAL PRIMARY KEY,

                name TEXT NOT NULL
            );
        """).format(table_id)
    )

    # -----------------------------------------------------
    # ADD MISSING COLUMNS
    # -----------------------------------------------------

    cur.execute(
        sql.SQL("""
            ALTER TABLE {}
                ADD COLUMN IF NOT EXISTS name TEXT;
        """).format(table_id)
    )

    # -----------------------------------------------------
    # UNIQUE INDEX: WATCHLIST NAME
    # -----------------------------------------------------

    cur.execute(
        sql.SQL("""
            CREATE UNIQUE INDEX IF NOT EXISTS {}
            ON {} (name);
        """).format(
            sql.Identifier("uq_chart_watchlists_name"),
            table_id
        )
    )


# =========================================================
# CREATE / UPDATE CHART WATCHLIST ITEMS TABLE
# =========================================================

def create_chart_watchlist_items_table(cur):

    table = "chart_watchlist_items"
    table_id = sql.Identifier(table)

    # -----------------------------------------------------
    # CREATE TABLE
    # -----------------------------------------------------

    cur.execute(
        sql.SQL("""
            CREATE TABLE IF NOT EXISTS {} (

                item_id SERIAL PRIMARY KEY,

                watchlist_id INTEGER NOT NULL
                    REFERENCES chart_watchlists(watchlist_id)
                    ON DELETE CASCADE,

                section TEXT NOT NULL DEFAULT 'WATCHLIST',

                asset_class TEXT NOT NULL,

                symbol_id INTEGER NOT NULL,

                symbol TEXT NOT NULL,

                name TEXT,

                sort_order INTEGER DEFAULT 0

            );
        """).format(table_id)
    )

    # -----------------------------------------------------
    # ADD MISSING COLUMNS
    # -----------------------------------------------------

    cur.execute(
        sql.SQL("""
            ALTER TABLE {}
                ADD COLUMN IF NOT EXISTS watchlist_id INTEGER,
                ADD COLUMN IF NOT EXISTS section TEXT DEFAULT 'WATCHLIST',
                ADD COLUMN IF NOT EXISTS asset_class TEXT,
                ADD COLUMN IF NOT EXISTS symbol_id INTEGER,
                ADD COLUMN IF NOT EXISTS symbol TEXT,
                ADD COLUMN IF NOT EXISTS name TEXT,
                ADD COLUMN IF NOT EXISTS sort_order INTEGER DEFAULT 0;
        """).format(table_id)
    )

    # -----------------------------------------------------
    # UNIQUE INDEX: WATCHLIST + ASSET + SYMBOL
    # -----------------------------------------------------

    cur.execute(
        sql.SQL("""
            CREATE UNIQUE INDEX IF NOT EXISTS {}
            ON {} (
                watchlist_id,
                asset_class,
                symbol_id
            );
        """).format(
            sql.Identifier("uq_chart_watchlist_items_symbol"),
            table_id
        )
    )

    # -----------------------------------------------------
    # INDEX: WATCHLIST
    # -----------------------------------------------------

    cur.execute(
        sql.SQL("""
            CREATE INDEX IF NOT EXISTS {}
            ON {} (
                watchlist_id,
                sort_order
            );
        """).format(
            sql.Identifier("idx_chart_watchlist_items_watchlist"),
            table_id
        )
    )

    # -----------------------------------------------------
    # INDEX: ASSET CLASS + SYMBOL
    # -----------------------------------------------------

    cur.execute(
        sql.SQL("""
            CREATE INDEX IF NOT EXISTS {}
            ON {} (
                asset_class,
                symbol_id
            );
        """).format(
            sql.Identifier("idx_chart_watchlist_items_symbol"),
            table_id
        )
    )


# =========================================================
# CREATE / UPDATE CHART DRAWINGS TABLE
# =========================================================

def create_chart_drawings_table(cur):

    table = "chart_drawings"
    table_id = sql.Identifier(table)

    # -----------------------------------------------------
    # CREATE TABLE
    # -----------------------------------------------------

    cur.execute(
        sql.SQL("""
            CREATE TABLE IF NOT EXISTS {} (

                drawing_id SERIAL PRIMARY KEY,

                asset_class TEXT NOT NULL,

                symbol_id INTEGER NOT NULL,

                kind TEXT NOT NULL,

                points JSONB NOT NULL,

                created_at TIMESTAMPTZ DEFAULT NOW()

            );
        """).format(table_id)
    )

    # -----------------------------------------------------
    # ADD MISSING COLUMNS
    # -----------------------------------------------------

    cur.execute(
        sql.SQL("""
            ALTER TABLE {}
                ADD COLUMN IF NOT EXISTS asset_class TEXT,
                ADD COLUMN IF NOT EXISTS symbol_id INTEGER,
                ADD COLUMN IF NOT EXISTS kind TEXT,
                ADD COLUMN IF NOT EXISTS points JSONB,
                ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT NOW();
        """).format(table_id)
    )

    # -----------------------------------------------------
    # INDEX: ASSET CLASS + SYMBOL
    # -----------------------------------------------------

    cur.execute(
        sql.SQL("""
            CREATE INDEX IF NOT EXISTS {}
            ON {} (
                asset_class,
                symbol_id
            );
        """).format(
            sql.Identifier("idx_chart_drawings_symbol"),
            table_id
        )
    )

    # -----------------------------------------------------
    # INDEX: DRAWING CREATION DATE
    # -----------------------------------------------------

    cur.execute(
        sql.SQL("""
            CREATE INDEX IF NOT EXISTS {}
            ON {} (
                created_at DESC
            );
        """).format(
            sql.Identifier("idx_chart_drawings_created_at"),
            table_id
        )
    )


# =========================================================
# CREATE ALL CHART TABLES
# =========================================================

def create_chart_tables(cur):

    try:

        log("========== CHART TABLE SETUP START ==========")

        # -------------------------------------------------
        # WATCHLISTS
        # -------------------------------------------------

        try:

            log("📦 Creating chart_watchlists")

            create_chart_watchlists_table(cur)

            log("✅ chart_watchlists ready")

        except Exception as e:

            log(f"❌ Failed creating chart_watchlists: {e}")
            raise

        # -------------------------------------------------
        # WATCHLIST ITEMS
        # -------------------------------------------------

        try:

            log("📦 Creating chart_watchlist_items")

            create_chart_watchlist_items_table(cur)

            log("✅ chart_watchlist_items ready")

        except Exception as e:

            log(f"❌ Failed creating chart_watchlist_items: {e}")
            raise

        # -------------------------------------------------
        # DRAWINGS
        # -------------------------------------------------

        try:

            log("📦 Creating chart_drawings")

            create_chart_drawings_table(cur)

            log("✅ chart_drawings ready")

        except Exception as e:

            log(f"❌ Failed creating chart_drawings: {e}")
            raise

        # -------------------------------------------------
        # DEFAULT WATCHLIST
        # -------------------------------------------------

        cur.execute(
            """
            INSERT INTO chart_watchlists (name)
            VALUES (%s)
            ON CONFLICT (name) DO NOTHING;
            """,
            (DEFAULT_WATCHLIST,)
        )

        log(
            f"✅ Default chart watchlist ready: "
            f"{DEFAULT_WATCHLIST}"
        )

        log("🚀 All chart tables created successfully")

    except Exception as e:

        log(f"🔥 ERROR in create_chart_tables: {e}")
        raise


# =========================================================
# ENSURE CHART SCHEMA
# =========================================================

def ensure_schema():

    from database.connection import get_db_connection_cm

    try:

        with get_db_connection_cm() as conn:

            with conn.cursor() as cur:

                create_chart_tables(cur)

            conn.commit()

        log("✅ Chart application schema ready")

    except Exception as e:

        log(f"🔥 ERROR ensuring chart schema: {e}")
        raise
