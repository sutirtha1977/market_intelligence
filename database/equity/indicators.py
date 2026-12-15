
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
# =========================================================

INDICATOR_COLUMNS = {

    # -----------------------------------------------------
    # MOVING AVERAGES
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

    # -----------------------------------------------------
    # VOLUME MOVING AVERAGES
    # -----------------------------------------------------

    "sma_10_vol": "DOUBLE PRECISION DEFAULT 0",
    "sma_20_vol": "DOUBLE PRECISION DEFAULT 0",

    # -----------------------------------------------------
    # RSI INDICATORS
    # -----------------------------------------------------

    "rsi_3": "DOUBLE PRECISION DEFAULT 0",
    "rsi_9": "DOUBLE PRECISION DEFAULT 0",
    "rsi_14": "DOUBLE PRECISION DEFAULT 0",
    "rsi_10_ema_21": "DOUBLE PRECISION DEFAULT 0",

    "ema_rsi_9_3": "DOUBLE PRECISION DEFAULT 0",
    "ema_rsi_9_5": "DOUBLE PRECISION DEFAULT 0",
    "wma_rsi_9_21": "DOUBLE PRECISION DEFAULT 0",

    # -----------------------------------------------------
    # BOLLINGER BANDS
    # -----------------------------------------------------

    "bb_upper": "DOUBLE PRECISION DEFAULT 0",
    "bb_middle": "DOUBLE PRECISION DEFAULT 0",
    "bb_lower": "DOUBLE PRECISION DEFAULT 0",

    # -----------------------------------------------------
    # RELATIVE STRENGTH
    # -----------------------------------------------------

    "rs": "DOUBLE PRECISION",
    "rs_ma": "DOUBLE PRECISION",
    "rs_slope": "DOUBLE PRECISION",

    "rs_ma_rising": "BOOLEAN",
    "rs_ma_falling": "BOOLEAN",

    # -----------------------------------------------------
    # VOLATILITY / ATR
    # -----------------------------------------------------

    # "atr_10": "DOUBLE PRECISION",

    # -----------------------------------------------------
    # CHANDELIER EXIT
    # -----------------------------------------------------

    "ce_long_stop": "DOUBLE PRECISION",
    "ce_short_stop": "DOUBLE PRECISION",

    "ce_direction": "SMALLINT",
    "ce_buy_signal": "BOOLEAN DEFAULT FALSE",
    "ce_sell_signal": "BOOLEAN DEFAULT FALSE",

    # -----------------------------------------------------
    # VOLUME INDICATORS
    # -----------------------------------------------------

    "obv": "DOUBLE PRECISION",
    "obv_sma_21": "DOUBLE PRECISION",
}


# =========================================================
# COLUMN REMARKS
# =========================================================

INDICATOR_COLUMN_REMARKS = {

    # -----------------------------------------------------
    # MOVING AVERAGES
    # -----------------------------------------------------

    "ema_3": "3-period Exponential Moving Average of adjusted closing price.",
    "ema_5": "5-period Exponential Moving Average of adjusted closing price.",
    "ema_7": "7-period Exponential Moving Average of adjusted closing price.",
    "ema_9": "9-period Exponential Moving Average of adjusted closing price.",
    "ema_10": "10-period Exponential Moving Average of adjusted closing price.",

    "sma_20": "20-period Simple Moving Average of adjusted closing price.",
    "sma_50": "50-period Simple Moving Average of adjusted closing price.",
    "sma_100": "100-period Simple Moving Average of adjusted closing price.",
    "sma_200": "200-period Simple Moving Average of adjusted closing price.",

    # -----------------------------------------------------
    # VOLUME MOVING AVERAGES
    # -----------------------------------------------------

    "sma_10_vol": "10-period Simple Moving Average of trading volume.",
    "sma_20_vol": "20-period Simple Moving Average of trading volume.",

    # -----------------------------------------------------
    # RSI INDICATORS
    # -----------------------------------------------------

    "rsi_3": "3-period Relative Strength Index calculated using adjusted closing price.",
    "rsi_9": "9-period Relative Strength Index calculated using adjusted closing price.",
    "rsi_14": "14-period Relative Strength Index calculated using adjusted closing price.",

    "rsi_10_ema_21": (
        "10-period Relative Strength Index calculated using "
        "the 21-period EMA of adjusted closing price."
    ),

    "ema_rsi_9_3": "3-period Exponential Moving Average of RSI(9).",
    "ema_rsi_9_5": "5-period Exponential Moving Average of RSI(9).",
    "wma_rsi_9_21": "21-period Weighted Moving Average of RSI(9).",

    # -----------------------------------------------------
    # BOLLINGER BANDS
    # -----------------------------------------------------

    "bb_upper": "Upper Bollinger Band: 20-period SMA plus 2 standard deviations.",
    "bb_middle": "Middle Bollinger Band: 20-period Simple Moving Average.",
    "bb_lower": "Lower Bollinger Band: 20-period SMA minus 2 standard deviations.",

    # -----------------------------------------------------
    # RELATIVE STRENGTH
    # -----------------------------------------------------

    "rs": "Relative Strength ratio against the associated benchmark index.",
    "rs_ma": "Moving Average of the Relative Strength ratio.",
    "rs_slope": "Slope of the Relative Strength moving average.",

    "rs_ma_rising": "TRUE when the Relative Strength moving average is rising.",
    "rs_ma_falling": "TRUE when the Relative Strength moving average is falling.",

    # -----------------------------------------------------
    # VOLATILITY / ATR
    # -----------------------------------------------------

    "atr_10": "10-period Average True Range, measuring market volatility.",

    # -----------------------------------------------------
    # CHANDELIER EXIT
    # -----------------------------------------------------

    "ce_long_stop": (
        "Chandelier Exit Long Stop: Highest High over 10 periods "
        "minus 2 times ATR(10)."
    ),

    "ce_short_stop": (
        "Chandelier Exit Short Stop: Lowest Low over 10 periods "
        "plus 2 times ATR(10)."
    ),

    "ce_direction": (
        "Chandelier Exit direction: 1 = bullish, -1 = bearish. "
        "Calculated using previous candle's trailing stops."
    ),

    "ce_buy_signal": (
        "Chandelier Exit Buy signal: TRUE when direction changes "
        "from bearish (-1) to bullish (1)."
    ),

    "ce_sell_signal": (
        "Chandelier Exit Sell signal: TRUE when direction changes "
        "from bullish (1) to bearish (-1)."
    ),

    # -----------------------------------------------------
    # VOLUME INDICATORS
    # -----------------------------------------------------

    "obv": "On Balance Volume calculated from closing price and trading volume.",

    "obv_sma_21": "21-period Simple Moving Average of On Balance Volume.",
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
    # ENSURE COLUMN DEFAULT VALUES
    # -----------------------------------------------------

    default_columns = {}

    for column, definition in INDICATOR_COLUMNS.items():

        parts = definition.split("DEFAULT", 1)

        if len(parts) == 2:
            default_columns[column] = parts[1].strip()

    if default_columns:

        alter_defaults = sql.SQL(", ").join(
            sql.SQL("ALTER COLUMN {} SET DEFAULT {}").format(
                sql.Identifier(column),
                sql.SQL(default_value)
            )
            for column, default_value in default_columns.items()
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
