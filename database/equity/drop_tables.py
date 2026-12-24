"""Drop the application's tables before a full rebuild."""

from psycopg2 import sql

from config.logger import log

# WARNING: this includes source data (symbols, prices, company info, holidays),
# not just calculated tables. After a drop, everything must be loaded again.
TABLES_TO_DROP = [
    # Currency
    "currency_master",

    # NSE
    "nse_india_index_constituents",
    "nse_india_index_srt",
    "nse_holidays",

    # Scanner
    "scanner_signals",

    # VIX
    "nse_vix_features",

    # Prices
    "yahoo_india_equity_price",
    "yahoo_india_index_price",
    "nse_india_index_price",
    "yahoo_usa_equity_price",
    "yahoo_global_index_price",
    "yahoo_commodity_price",
    "yahoo_crypto_price",
    "yahoo_forex_price",

    # Indicators
    "yahoo_india_equity_indicators",
    "yahoo_india_index_indicators",
    "nse_india_index_indicators",
    "yahoo_usa_equity_indicators",
    "yahoo_global_index_indicators",
    "yahoo_commodity_indicators",
    "yahoo_crypto_indicators",
    "yahoo_forex_indicators",

    # Symbols (parent tables)
    "yahoo_india_equity_symbols",
    "yahoo_india_index_symbols",
    "nse_india_index_symbols",
    "yahoo_usa_equity_symbols",
    "yahoo_global_index_symbols",
    "yahoo_commodity_symbols",
    "yahoo_crypto_symbols",
    "yahoo_forex_symbols",

    # Symbol info
    "yahoo_india_equity_symbols_info",
    "yahoo_india_index_symbols_info",
    "nse_india_index_symbols_info",
    "yahoo_usa_equity_symbols_info",
    "yahoo_global_index_symbols_info",
    "yahoo_commodity_symbols_info",
    "yahoo_crypto_symbols_info",
    "yahoo_forex_symbols_info",
]


def drop_all_tables(cur, conn) -> None:
    """Drop every table in TABLES_TO_DROP inside the caller's transaction."""
    for table in TABLES_TO_DROP:
        cur.execute(
            sql.SQL("DROP TABLE IF EXISTS {} CASCADE").format(sql.Identifier(table))
        )
        log(f"Dropped table: {table}")
    log(f"Dropped {len(TABLES_TO_DROP)} tables")
