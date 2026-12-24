"""Schema for the unified `scanner_signals` table."""

from psycopg2 import sql

from config.logger import log

SIGNAL_KEY = (
    "asset_type",
    "scanner_name",
    "symbol_id",
    "signal_date",
    "signal_timeframe",
)

# Single definition used by CREATE TABLE, ALTER TABLE and the signal store.
SIGNAL_COLUMNS = {
    "asset_type": "TEXT NOT NULL",
    "scanner_name": "TEXT NOT NULL",
    "scanner_bias": "TEXT",
    "symbol_id": "INTEGER NOT NULL",
    "symbol": "TEXT NOT NULL",
    "signal_date": "DATE NOT NULL",
    "signal_timeframe": "TEXT NOT NULL",
    # Price bar
    "signal_open": "REAL",
    "signal_high": "REAL",
    "signal_low": "REAL",
    "signal_close": "REAL",
    "signal_adj_close": "REAL",
    "signal_pct_price_change": "REAL",
    "marketcap": "BIGINT",
    "sector": "TEXT",
    "signal_volume": "BIGINT",
    # Moving averages
    "signal_sma_20": "DOUBLE PRECISION",
    "signal_sma_50": "DOUBLE PRECISION",
    "signal_sma_100": "DOUBLE PRECISION",
    "signal_sma_200": "DOUBLE PRECISION",
    # RSI
    "signal_rsi_3": "DOUBLE PRECISION",
    "signal_rsi_9": "DOUBLE PRECISION",
    "signal_rsi_10_ema_21": "DOUBLE PRECISION",
    "signal_ema_rsi_9_3": "DOUBLE PRECISION",
    "signal_wma_rsi_9_21": "DOUBLE PRECISION",
    # Bollinger bands
    "signal_bb_upper": "DOUBLE PRECISION",
    "signal_bb_middle": "DOUBLE PRECISION",
    "signal_bb_lower": "DOUBLE PRECISION",
    # Relative strength
    "signal_rs": "DOUBLE PRECISION",
    "signal_rs_ma": "DOUBLE PRECISION",
    "signal_rs_slope": "DOUBLE PRECISION",
    "signal_rs_ma_rising": "BOOLEAN",
    "signal_rs_ma_falling": "BOOLEAN",
    # On-balance volume
    "signal_obv": "DOUBLE PRECISION",
    "signal_obv_sma_13": "DOUBLE PRECISION",
    "signal_obv_sma_21": "DOUBLE PRECISION",
}

INDEXES = {
    "idx_ss_scan": "asset_type, scanner_name, signal_timeframe, signal_date DESC",
    "idx_ss_asset_date": "asset_type, signal_date DESC",
    "idx_ss_symbol": "symbol_id, signal_timeframe, signal_date DESC",
}


def create_scanner_tables(cur) -> None:
    """Create the table, add columns missing from older installs, add indexes."""
    table = sql.Identifier("scanner_signals")
    definitions = {
        name: sql.SQL("{} {}").format(sql.Identifier(name), sql.SQL(kind))
        for name, kind in SIGNAL_COLUMNS.items()
    }
    cur.execute(
        sql.SQL("CREATE TABLE IF NOT EXISTS {} ({}, PRIMARY KEY ({}))").format(
            table,
            sql.SQL(", ").join(definitions.values()),
            sql.SQL(", ").join(map(sql.Identifier, SIGNAL_KEY)),
        )
    )
    # NOT NULL columns are part of the original table, so only nullable ones
    # can be missing.
    cur.execute(
        sql.SQL("ALTER TABLE {} {}").format(
            table,
            sql.SQL(", ").join(
                sql.SQL("ADD COLUMN IF NOT EXISTS {}").format(definitions[name])
                for name, kind in SIGNAL_COLUMNS.items()
                if "NOT NULL" not in kind
            ),
        )
    )
    for name, columns in INDEXES.items():
        cur.execute(
            sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} ({})").format(
                sql.Identifier(name), table, sql.SQL(columns)
            )
        )
    log("Scanner signals table ready")
