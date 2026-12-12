#database/equity/scanner.py
from config.logger import log


def create_scanner_tables(cur):

    try:

        # =====================================================
        # UNIFIED SCANNER SIGNALS
        # =====================================================
        cur.execute("""
        CREATE TABLE IF NOT EXISTS scanner_signals (

            asset_type TEXT NOT NULL,
            scanner_type TEXT NOT NULL,

            symbol_id INTEGER NOT NULL,
            signal_date DATE NOT NULL,

            timeframe TEXT NOT NULL,

            signal_week_open REAL,
            signal_week_high REAL,
            signal_week_low REAL,
            signal_week_close REAL,

            pct_price_change REAL,
            associated_index TEXT NOT NULL,

            PRIMARY KEY (
                asset_type,
                scanner_type,
                symbol_id,
                signal_date,
                timeframe
            )
        );
        """)

        log("📦 Created scanner_signals table")

        # =====================================================
        # FAST SCANNER QUERIES
        # =====================================================
        cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_ss_scan
        ON scanner_signals (
            asset_type,
            scanner_type,
            timeframe,
            signal_date DESC
        );
        """)

        log("⚡ Created idx_ss_scan")

        # =====================================================
        # FAST SYMBOL HISTORY LOOKUPS
        # =====================================================
        cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_ss_symbol
        ON scanner_signals (
            symbol_id,
            timeframe,
            signal_date DESC
        );
        """)

        log("⚡ Created idx_ss_symbol")

        log("✅ create_scanner_tables completed successfully")

    except Exception as e:
        log(f"🔥 ERROR in create_scanner_tables: {e}")
        raise
