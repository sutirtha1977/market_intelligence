# database/equity/scanner.py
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

            -- =============================================
            -- SIGNAL VOLUME
            -- =============================================

            signal_volume BIGINT,

            -- =============================================
            -- MOVING AVERAGES
            -- =============================================

            signal_sma_20 DOUBLE PRECISION,
            signal_sma_50 DOUBLE PRECISION,
            signal_sma_100 DOUBLE PRECISION,
            signal_sma_200 DOUBLE PRECISION,

            -- =============================================
            -- RSI INDICATORS
            -- =============================================

            signal_rsi_3 DOUBLE PRECISION,
            signal_rsi_9 DOUBLE PRECISION,
            signal_rsi_10_ema_21 DOUBLE PRECISION,

            signal_ema_rsi_9_3 DOUBLE PRECISION,
            signal_wma_rsi_9_21 DOUBLE PRECISION,

            -- =============================================
            -- BOLLINGER BANDS
            -- =============================================

            signal_bb_upper DOUBLE PRECISION,
            signal_bb_middle DOUBLE PRECISION,
            signal_bb_lower DOUBLE PRECISION,

            -- =============================================
            -- CHANDELIER EXIT
            -- =============================================

            signal_ce_long_stop DOUBLE PRECISION,
            signal_ce_short_stop DOUBLE PRECISION,

            signal_ce_direction SMALLINT,

            signal_ce_buy_signal BOOLEAN DEFAULT FALSE,
            signal_ce_sell_signal BOOLEAN DEFAULT FALSE,

            -- =============================================
            -- RELATIVE STRENGTH
            -- =============================================

            signal_rs DOUBLE PRECISION,
            signal_rs_ma DOUBLE PRECISION,
            signal_rs_slope DOUBLE PRECISION,

            signal_rs_ma_rising BOOLEAN,
            signal_rs_ma_falling BOOLEAN,

            -- =============================================
            -- ON BALANCE VOLUME
            -- =============================================

            signal_obv DOUBLE PRECISION,
            signal_obv_sma_21 DOUBLE PRECISION,

            -- =============================================
            -- PRIMARY KEY
            -- =============================================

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
        # ADD MISSING COLUMNS TO EXISTING TABLES
        # =====================================================

        cur.execute("""

        ALTER TABLE scanner_signals

            ADD COLUMN IF NOT EXISTS signal_volume BIGINT,

            ADD COLUMN IF NOT EXISTS signal_sma_20 DOUBLE PRECISION,
            ADD COLUMN IF NOT EXISTS signal_sma_50 DOUBLE PRECISION,
            ADD COLUMN IF NOT EXISTS signal_sma_100 DOUBLE PRECISION,
            ADD COLUMN IF NOT EXISTS signal_sma_200 DOUBLE PRECISION,

            ADD COLUMN IF NOT EXISTS signal_rsi_3 DOUBLE PRECISION,
            ADD COLUMN IF NOT EXISTS signal_rsi_9 DOUBLE PRECISION,
            ADD COLUMN IF NOT EXISTS signal_rsi_10_ema_21 DOUBLE PRECISION,

            ADD COLUMN IF NOT EXISTS signal_ema_rsi_9_3 DOUBLE PRECISION,
            ADD COLUMN IF NOT EXISTS signal_wma_rsi_9_21 DOUBLE PRECISION,

            ADD COLUMN IF NOT EXISTS signal_bb_upper DOUBLE PRECISION,
            ADD COLUMN IF NOT EXISTS signal_bb_middle DOUBLE PRECISION,
            ADD COLUMN IF NOT EXISTS signal_bb_lower DOUBLE PRECISION,

            ADD COLUMN IF NOT EXISTS signal_ce_long_stop DOUBLE PRECISION,
            ADD COLUMN IF NOT EXISTS signal_ce_short_stop DOUBLE PRECISION,

            ADD COLUMN IF NOT EXISTS signal_ce_direction SMALLINT,

            ADD COLUMN IF NOT EXISTS signal_ce_buy_signal BOOLEAN DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS signal_ce_sell_signal BOOLEAN DEFAULT FALSE,

            ADD COLUMN IF NOT EXISTS signal_rs DOUBLE PRECISION,
            ADD COLUMN IF NOT EXISTS signal_rs_ma DOUBLE PRECISION,
            ADD COLUMN IF NOT EXISTS signal_rs_slope DOUBLE PRECISION,

            ADD COLUMN IF NOT EXISTS signal_rs_ma_rising BOOLEAN,
            ADD COLUMN IF NOT EXISTS signal_rs_ma_falling BOOLEAN,

            ADD COLUMN IF NOT EXISTS signal_obv DOUBLE PRECISION,
            ADD COLUMN IF NOT EXISTS signal_obv_sma_21 DOUBLE PRECISION;

        """)

        log("✅ Added missing signal indicator columns")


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
        ON scanner_signals (
            asset_type,
            signal_date DESC
        );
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