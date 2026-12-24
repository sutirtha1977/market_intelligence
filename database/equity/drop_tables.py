"""Drop the derived tables that can be rebuilt from stored prices."""

from psycopg2 import sql

from config.db_config import ASSET_KEYS, asset_tables
from config.logger import log

# Only derived data is listed. Symbols, company info, prices, VIX, holidays and
# index constituents are source data and are never dropped from the UI.
TABLES_TO_DROP = [
    "scanner_signals",
    *(asset_tables(key)["indicator"] for key in ASSET_KEYS),
]


def drop_all_tables(cur, conn) -> None:
    """Drop every table in TABLES_TO_DROP inside the caller's transaction."""
    for table in TABLES_TO_DROP:
        cur.execute(
            sql.SQL("DROP TABLE IF EXISTS {} CASCADE").format(sql.Identifier(table))
        )
        log(f"Dropped table: {table}")
    log(f"Dropped {len(TABLES_TO_DROP)} derived tables")
