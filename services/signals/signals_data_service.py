
import pandas as pd

from psycopg2 import sql
from psycopg2.extras import RealDictCursor

from config.logger import log
from database.connection import get_db_connection_cm

from database.equity.price import PRICE_TABLES
from database.equity.indicators import INDICATOR_TABLES


# =========================================================
# TABLE CONFIGURATION
# =========================================================

PRICE_TABLE_MAP = {
    prefix: f"{prefix}_price"
    for prefix, _ in PRICE_TABLES
}

INDICATOR_TABLE_MAP = {
    prefix: f"{prefix}_indicators"
    for prefix, _ in INDICATOR_TABLES
}

SYMBOL_TABLE_MAP = {
    prefix: symbol_table
    for prefix, symbol_table in PRICE_TABLES
}

ASSET_TABLE_MAP = {
    asset_type: {
        "symbol_table": SYMBOL_TABLE_MAP[asset_type],
        "price_table": PRICE_TABLE_MAP[asset_type],
        "indicator_table": INDICATOR_TABLE_MAP[asset_type],
    }
    for asset_type in PRICE_TABLE_MAP
    if asset_type in INDICATOR_TABLE_MAP
}


# =========================================================
# FETCH SCANNER SIGNALS WITH LATEST MARKET DATA
# =========================================================

def fetch_scanner_signals_with_latest_data() -> pd.DataFrame:

    results = []

    try:

        with get_db_connection_cm() as conn:

            with conn.cursor(
                cursor_factory=RealDictCursor
            ) as cur:

                # =========================================
                # GET ASSET TYPES
                # =========================================

                cur.execute("""
                    SELECT DISTINCT asset_type
                    FROM scanner_signals
                    ORDER BY asset_type;
                """)

                asset_types = [
                    row["asset_type"]
                    for row in cur.fetchall()
                ]

                if not asset_types:
                    return pd.DataFrame()

                # =========================================
                # PROCESS EACH ASSET TYPE
                # =========================================

                for asset_type in asset_types:

                    table_config = ASSET_TABLE_MAP.get(asset_type)

                    if table_config is None:
                        raise ValueError(
                            f"Unsupported asset_type: {asset_type}"
                        )

                    symbol_table = table_config["symbol_table"]
                    price_table = table_config["price_table"]
                    indicator_table = table_config["indicator_table"]

                    log(f"Fetching scanner data for {asset_type}")

                    # =====================================
                    # MAIN QUERY
                    # =====================================

                    query = sql.SQL("""

                        SELECT

                            -- SYMBOL
                            sym.symbol AS symbol_name,

                            -- SIGNAL
                            s.asset_type,
                            s.scanner_type,
                            s.symbol_id,
                            s.signal_date,
                            s.timeframe,

                            s.signal_week_open,
                            s.signal_week_high,
                            s.signal_week_low,
                            s.signal_week_close,

                            s.pct_price_change,
                            s.associated_index,

                            -- DAILY PRICE
                            dp.open AS daily_open,
                            dp.high AS daily_high,
                            dp.low AS daily_low,
                            dp.close AS daily_close,

                            -- DAILY SMA 20
                            di.sma_20 AS daily_sma_20,

                            -- WEEKLY PRICE
                            wp.open AS weekly_open,
                            wp.high AS weekly_high,
                            wp.low AS weekly_low,
                            wp.close AS weekly_close,

                            -- WEEKLY SMA 20
                            wi.sma_20 AS weekly_sma_20

                        FROM scanner_signals s

                        -- SYMBOL TABLE
                        LEFT JOIN {} sym
                            ON sym.symbol_id = s.symbol_id

                        -- LATEST DAILY PRICE
                        LEFT JOIN LATERAL (
                            SELECT
                                open,
                                high,
                                low,
                                close
                            FROM {}
                            WHERE
                                symbol_id = s.symbol_id
                                AND timeframe = '1d'
                            ORDER BY date DESC
                            LIMIT 1
                        ) dp ON TRUE

                        -- LATEST DAILY SMA 20
                        LEFT JOIN LATERAL (
                            SELECT sma_20
                            FROM {}
                            WHERE
                                symbol_id = s.symbol_id
                                AND timeframe = '1d'
                            ORDER BY date DESC
                            LIMIT 1
                        ) di ON TRUE

                        -- LATEST WEEKLY PRICE
                        LEFT JOIN LATERAL (
                            SELECT
                                open,
                                high,
                                low,
                                close
                            FROM {}
                            WHERE
                                symbol_id = s.symbol_id
                                AND timeframe = '1wk'
                            ORDER BY date DESC
                            LIMIT 1
                        ) wp ON TRUE

                        -- LATEST WEEKLY SMA 20
                        LEFT JOIN LATERAL (
                            SELECT sma_20
                            FROM {}
                            WHERE
                                symbol_id = s.symbol_id
                                AND timeframe = '1wk'
                            ORDER BY date DESC
                            LIMIT 1
                        ) wi ON TRUE

                        WHERE s.asset_type = %s

                        ORDER BY
                            s.signal_date DESC,
                            s.symbol_id;

                    """).format(
                        sql.Identifier(symbol_table),
                        sql.Identifier(price_table),
                        sql.Identifier(indicator_table),
                        sql.Identifier(price_table),
                        sql.Identifier(indicator_table),
                    )

                    cur.execute(query, (asset_type,))

                    rows = cur.fetchall()

                    results.extend(dict(row) for row in rows)

                    log(
                        f"Fetched {len(rows)} scanner records "
                        f"for {asset_type}"
                    )

        # =============================================
        # RETURN DATAFRAME
        # =============================================

        df = pd.DataFrame(results)

        log(
            f"Scanner data enrichment completed. "
            f"Total records: {len(df)}"
        )

        return df

    except Exception as e:

        log(f"Failed to fetch enriched scanner signals: {e}")
        raise
