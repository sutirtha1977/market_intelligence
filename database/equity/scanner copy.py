# database/equity/scanner copy.py

from config.logger import log


def create_scanner_tables(cur):

    try:

        # =====================================================
        # UNIFIED SCANNER SIGNALS
        # =====================================================
        cur.execute("""
        CREATE TABLE IF NOT EXISTS scanner_signals (

            asset_type TEXT NOT NULL,
            scanner_name TEXT NOT NULL,
            scanner_bias TEXT,

            symbol_id INTEGER NOT NULL,
            symbol TEXT NOT NULL,
            signal_date DATE NOT NULL,

            signal_timeframe TEXT NOT NULL,

            signal_open REAL,
            signal_high REAL,
            signal_low REAL,
            signal_close REAL,

            signal_pct_price_change REAL,

            marketcap BIGINT,
            sector TEXT,

            PRIMARY KEY (
                asset_type,
                scanner_name,
                symbol_id,
                signal_date,
                signal_timeframe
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
            scanner_name,
            signal_timeframe,
            signal_date DESC
        );
        """)

        log("⚡ Created idx_ss_scan")

        # =====================================================
        # RECENT SIGNALS BY ASSET
        # =====================================================
        cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_ss_asset_date
        ON scanner_signals (asset_type, signal_date DESC);
        """)

        log("⚡ Created idx_ss_asset_date")

        # =====================================================
        # FAST SYMBOL HISTORY LOOKUPS
        # =====================================================
        cur.execute("""
        CREATE INDEX IF NOT EXISTS idx_ss_symbol
        ON scanner_signals (
            symbol_id,
            signal_timeframe,
            signal_date DESC
        );
        """)

        log("⚡ Created idx_ss_symbol")

        log("✅ create_scanner_tables completed successfully")

    except Exception as e:
        log(f"🔥 ERROR in create_scanner_tables: {e}")
        raise
