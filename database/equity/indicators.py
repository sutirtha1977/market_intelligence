#database/equity/indicators.py
from psycopg2 import sql
from config.logger import log


# =========================================================
# INDICATOR TABLE CONFIGURATION
# =========================================================

INDICATOR_TABLES = [
    ("yahoo_india_equity", "yahoo_india_equity_symbols"),
    ("yahoo_usa_equity", "yahoo_usa_equity_symbols"),
    ("yahoo_global_index", "yahoo_global_index_symbols"),
    ("yahoo_india_index", "yahoo_india_index_symbols"),
    ("yahoo_commodity", "yahoo_commodity_symbols"),
    ("yahoo_crypto", "yahoo_crypto_symbols"),
    ("yahoo_forex", "yahoo_forex_symbols"),
    ("nse_india_index", "nse_india_index_symbols"),
]


# =========================================================
# INDICATOR COLUMN DEFINITIONS
#
# Existing columns are preserved.
# Only the requested new columns are added.
# =========================================================

INDICATOR_COLUMNS = {

    # -----------------------------------------------------
    # EXISTING MOVING AVERAGES
    # -----------------------------------------------------

    "ema_3": "DOUBLE PRECISION DEFAULT 0",
    "ema_5": "DOUBLE PRECISION DEFAULT 0",
    "ema_7": "DOUBLE PRECISION DEFAULT 0",
    "ema_9": "DOUBLE PRECISION DEFAULT 0",
    "ema_10": "DOUBLE PRECISION DEFAULT 0",

    "sma_20": "DOUBLE PRECISION DEFAULT 0",
    "sma_50": "DOUBLE PRECISION DEFAULT 0",
    "sma_100": "DOUBLE PRECISION DEFAULT 0",
    "sma_200": "DOUBLE PRECISION DEFAULT 0",

    "sma_10_vol": "DOUBLE PRECISION DEFAULT 0",
    "sma_20_vol": "DOUBLE PRECISION DEFAULT 0",

    # -----------------------------------------------------
    # EXISTING RSI
    # -----------------------------------------------------

    "rsi_3": "DOUBLE PRECISION DEFAULT 0",
    "rsi_9": "DOUBLE PRECISION DEFAULT 0",
    "rsi_14": "DOUBLE PRECISION DEFAULT 0",
    "rsi_10_ema_21": "DOUBLE PRECISION DEFAULT 0",

    "ema_rsi_9_3": "DOUBLE PRECISION DEFAULT 0",
    "ema_rsi_9_5": "DOUBLE PRECISION DEFAULT 0",
    "wma_rsi_9_21": "DOUBLE PRECISION DEFAULT 0",

    # -----------------------------------------------------
    # EXISTING MACD
    # -----------------------------------------------------

    "macd": "DOUBLE PRECISION DEFAULT 0",
    "macd_signal": "DOUBLE PRECISION DEFAULT 0",

    # -----------------------------------------------------
    # EXISTING BOLLINGER BANDS
    # -----------------------------------------------------

    "bb_upper": "DOUBLE PRECISION DEFAULT 0",
    "bb_middle": "DOUBLE PRECISION DEFAULT 0",
    "bb_lower": "DOUBLE PRECISION DEFAULT 0",

    # -----------------------------------------------------
    # EXISTING RELATIVE STRENGTH
    # -----------------------------------------------------

    "rs": "DOUBLE PRECISION",
    "rs_ma": "DOUBLE PRECISION",
    "rs_slope": "DOUBLE PRECISION",

    "rs_ma_rising": "BOOLEAN",
    "rs_ma_falling": "BOOLEAN",

    # =====================================================
    # NEW: TREND INDICATORS
    # =====================================================

    "adx_14": "DOUBLE PRECISION",
    "adx_20": "DOUBLE PRECISION",

    "plus_di_14": "DOUBLE PRECISION",
    "minus_di_14": "DOUBLE PRECISION",

    "plus_dm_14": "DOUBLE PRECISION",
    "minus_dm_14": "DOUBLE PRECISION",

    "supertrend": "DOUBLE PRECISION",
    "supertrend_direction": "SMALLINT",

    # =====================================================
    # NEW: MOMENTUM INDICATORS
    # =====================================================

    "roc_10": "DOUBLE PRECISION",
    "roc_20": "DOUBLE PRECISION",
    "rocp_10": "DOUBLE PRECISION",

    "willr_14": "DOUBLE PRECISION",

    "stoch_k": "DOUBLE PRECISION",
    "stoch_d": "DOUBLE PRECISION",

    "stochf_k": "DOUBLE PRECISION",
    "stochf_d": "DOUBLE PRECISION",

    "stochrsi_k": "DOUBLE PRECISION",
    "stochrsi_d": "DOUBLE PRECISION",

    "mfi_14": "DOUBLE PRECISION",

    # =====================================================
    # NEW: MACD VARIATIONS
    # =====================================================

    "macd_hist": "DOUBLE PRECISION",

    "macd_ext": "DOUBLE PRECISION",
    "macd_ext_signal": "DOUBLE PRECISION",
    "macd_ext_hist": "DOUBLE PRECISION",

    "macd_fix": "DOUBLE PRECISION",
    "macd_fix_signal": "DOUBLE PRECISION",
    "macd_fix_hist": "DOUBLE PRECISION",

    # =====================================================
    # NEW: VOLATILITY INDICATORS
    # =====================================================

    "atr_14": "DOUBLE PRECISION",
    "atr_20": "DOUBLE PRECISION",

    # =====================================================
    # NEW: VOLUME INDICATORS
    # =====================================================

    "obv": "DOUBLE PRECISION",
    
    # =====================================================
    # OBV SIGNAL LINES
    # =====================================================
    "obv_ema_21": "DOUBLE PRECISION",
    "obv_sma_21": "DOUBLE PRECISION",
}


# =========================================================
# COLUMN REMARKS
#
# PostgreSQL COMMENT ON COLUMN descriptions.
# =========================================================

INDICATOR_COLUMN_REMARKS = {

    "adx_14": "Average Directional Index (14-period). Measures trend strength.",
    "adx_20": "Average Directional Index (20-period). Measures trend strength.",

    "plus_di_14": "Positive Directional Indicator (+DI), 14-period.",
    "minus_di_14": "Negative Directional Indicator (-DI), 14-period.",

    "plus_dm_14": "Positive Directional Movement (+DM), 14-period.",
    "minus_dm_14": "Negative Directional Movement (-DM), 14-period.",

    "supertrend": "Supertrend indicator line, calculated using ATR.",
    "supertrend_direction": "Supertrend direction: 1 = bullish, -1 = bearish.",

    "roc_10": "Rate of Change (10-period), expressed as percentage.",
    "roc_20": "Rate of Change (20-period), expressed as percentage.",
    "rocp_10": "Rate of Change Percentage (10-period), expressed as decimal ratio.",

    "willr_14": "Williams %R momentum oscillator, 14-period.",

    "stoch_k": "Slow Stochastic %K line.",
    "stoch_d": "Slow Stochastic %D signal line.",

    "stochf_k": "Fast Stochastic %K line.",
    "stochf_d": "Fast Stochastic %D signal line.",

    "stochrsi_k": "Stochastic RSI %K line.",
    "stochrsi_d": "Stochastic RSI %D signal line.",

    "mfi_14": "Money Flow Index, 14-period. Volume-weighted momentum oscillator.",

    "macd_hist": "MACD histogram: MACD line minus MACD signal line.",

    "macd_ext": "MACD Extended variant main line.",
    "macd_ext_signal": "MACD Extended variant signal line.",
    "macd_ext_hist": "MACD Extended variant histogram.",

    "macd_fix": "MACD Fixed variant main line.",
    "macd_fix_signal": "MACD Fixed variant signal line.",
    "macd_fix_hist": "MACD Fixed variant histogram.",

    "atr_14": "Average True Range, 14-period. Measures price volatility.",
    "atr_20": "Average True Range, 20-period. Measures price volatility.",

    "obv": "On Balance Volume. Cumulative volume-based momentum indicator.",

    "obv_ema_21": "21-period Exponential Moving Average of OBV.",
    "obv_sma_21": "21-period Simple Moving Average of OBV.",
}


# =========================================================
# CREATE INDIVIDUAL INDICATOR TABLE
# =========================================================

def create_indicator_table(cur, prefix, symbol_table):

    table = f"{prefix}_indicators"

    table_id = sql.Identifier(table)
    symbol_table_id = sql.Identifier(symbol_table)

    # -----------------------------------------------------
    # CREATE TABLE
    # -----------------------------------------------------

    column_definitions = sql.SQL(", ").join(
        sql.SQL("{} {}").format(
            sql.Identifier(column),
            sql.SQL(definition)
        )
        for column, definition in INDICATOR_COLUMNS.items()
    )

    cur.execute(
        sql.SQL("""
            CREATE TABLE IF NOT EXISTS {} (

                symbol_id INTEGER NOT NULL,
                timeframe TEXT NOT NULL,
                date DATE NOT NULL,

                {},

                PRIMARY KEY (symbol_id, timeframe, date),

                FOREIGN KEY (symbol_id)
                    REFERENCES {} (symbol_id)
                    ON DELETE CASCADE

            );
        """).format(
            table_id,
            column_definitions,
            symbol_table_id
        )
    )

    # -----------------------------------------------------
    # ADD MISSING COLUMNS TO EXISTING TABLES
    # -----------------------------------------------------

    add_columns = sql.SQL(", ").join(
        sql.SQL("ADD COLUMN IF NOT EXISTS {} {}").format(
            sql.Identifier(column),
            sql.SQL(definition)
        )
        for column, definition in INDICATOR_COLUMNS.items()
    )

    cur.execute(
        sql.SQL("ALTER TABLE {} {}").format(
            table_id,
            add_columns
        )
    )

    # -----------------------------------------------------
    # ENSURE EXISTING DEFAULT VALUES
    # -----------------------------------------------------

    default_columns = [
        column
        for column, definition in INDICATOR_COLUMNS.items()
        if "DEFAULT 0" in definition
    ]

    if default_columns:

        alter_defaults = sql.SQL(", ").join(
            sql.SQL("ALTER COLUMN {} SET DEFAULT 0").format(
                sql.Identifier(column)
            )
            for column in default_columns
        )

        cur.execute(
            sql.SQL("ALTER TABLE {} {}").format(
                table_id,
                alter_defaults
            )
        )

    # -----------------------------------------------------
    # APPLY COLUMN REMARKS
    # -----------------------------------------------------

    for column, remark in INDICATOR_COLUMN_REMARKS.items():

        cur.execute(
            sql.SQL("COMMENT ON COLUMN {}.{} IS {}").format(
                table_id,
                sql.Identifier(column),
                sql.Literal(remark)
            )
        )

    # -----------------------------------------------------
    # RELATIVE STRENGTH INDEX
    # -----------------------------------------------------

    cur.execute(
        sql.SQL("""
            CREATE INDEX IF NOT EXISTS {}
            ON {} (timeframe, date, rs DESC);
        """).format(
            sql.Identifier(f"idx_{table}_tf_date_rs"),
            table_id
        )
    )

    # -----------------------------------------------------
    # BRIN DATE INDEX
    # -----------------------------------------------------

    cur.execute(
        sql.SQL("""
            CREATE INDEX IF NOT EXISTS {}
            ON {} USING BRIN (date);
        """).format(
            sql.Identifier(f"idx_{table}_date_brin"),
            table_id
        )
    )


# =========================================================
# CREATE ALL INDICATOR TABLES
# =========================================================

def create_indicator_tables(cur):

    try:

        log("========== INDICATOR TABLE SETUP START ==========")

        for prefix, symbol_table in INDICATOR_TABLES:

            table = f"{prefix}_indicators"

            try:

                log(f"📦 Creating indicator table: {table}")

                create_indicator_table(
                    cur,
                    prefix,
                    symbol_table
                )

                log(f"✅ Indicator table ready: {table}")

            except Exception as e:

                log(f"❌ Failed creating indicator table {table}: {e}")
                raise

        log("🚀 All indicator tables created successfully")

    except Exception as e:

        log(f"🔥 ERROR creating indicator tables: {e}")
        raise
