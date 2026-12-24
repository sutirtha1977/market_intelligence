"""Create or upgrade the equity schema in one transaction."""

from config.logger import log
from database.connection import get_db_connection_cm
from database.equity.currency import create_currency_master
from database.equity.drop_tables import drop_all_tables
from database.equity.indicators import create_indicator_tables
from database.equity.nse_tables import create_index_tables
from database.equity.price import create_price_tables
from database.equity.scanner import create_scanner_tables
from database.equity.symbols import create_symbol_tables
from database.equity.symbols_info import create_symbol_info_tables
from database.equity.vix import create_vix_table

# Parents come before the tables that reference them.
SCHEMA_STEPS = (
    create_currency_master,
    create_symbol_tables,
    create_symbol_info_tables,
    create_price_tables,
    create_indicator_tables,
    create_index_tables,
    create_vix_table,
    create_scanner_tables,
)


def create_equity_database(drop_existing: bool = False) -> None:
    """Create missing tables; optionally drop all listed tables first.

    Everything commits together, so a failure leaves the schema untouched.
    """
    log(f"Database setup started | drop_existing={drop_existing}")
    with get_db_connection_cm() as conn, conn.cursor() as cur:
        if drop_existing:
            drop_all_tables(cur, conn)
        for step in SCHEMA_STEPS:
            step(cur)
    log("Database setup complete")
