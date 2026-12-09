
# services/signals/signals_data_service.py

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
# PRICE POSITION CONSTANTS
# =========================================================

POSITION_ABOVE = "Above Weekly High"
POSITION_WITHIN = "Within Weekly Range"
POSITION_BELOW = "Below Weekly Low"
POSITION_UNAVAILABLE = "Unavailable"


# =========================================================
# CLASSIFY CURRENT PRICE POSITION
# =========================================================

def _classify_price_position(df: pd.DataFrame) -> pd.DataFrame:

    if df.empty:
        return df

    close = pd.to_numeric(
        df["daily_close"],
        errors="coerce"
    )

    week_high = pd.to_numeric(
        df["signal_week_high"],
        errors="coerce"
    )

    week_low = pd.to_numeric(
        df["signal_week_low"],
        errors="coerce"
    )

    # -----------------------------------------------------
    # VALIDATION
    # -----------------------------------------------------

    valid = (
        close.notna()
        & week_high.notna()
        & week_low.notna()
        & (week_high >= week_low)
    )

    # -----------------------------------------------------
    # CLASSIFICATION
    # -----------------------------------------------------

    df["price_position"] = POSITION_UNAVAILABLE

    df.loc[
        valid & (close > week_high),
        "price_position"
    ] = POSITION_ABOVE

    df.loc[
        valid & (close < week_low),
        "price_position"
    ] = POSITION_BELOW

    df.loc[
        valid
        & (close >= week_low)
        & (close <= week_high),
        "price_position"
    ] = POSITION_WITHIN

    # -----------------------------------------------------
    # DISTANCE FROM SIGNAL WEEK HIGH
    # -----------------------------------------------------

    df["distance_from_week_high_pct"] = (
        (close - week_high)
        .div(week_high.where(week_high != 0))
        .mul(100)
        .round(2)
    )

    # -----------------------------------------------------
    # DISTANCE FROM SIGNAL WEEK LOW
    # -----------------------------------------------------

    df["distance_from_week_low_pct"] = (
        (close - week_low)
        .div(week_low.where(week_low != 0))
        .mul(100)
        .round(2)
    )

    return df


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

                    log("No scanner signals found")

                    return pd.DataFrame()

                # =========================================
                # PROCESS EACH ASSET TYPE
                # =========================================

                for asset_type in asset_types:

                    table_config = ASSET_TABLE_MAP.get(
                        asset_type
                    )

                    if table_config is None:

                        log(
                            f"⚠️ Unsupported asset_type: "
                            f"{asset_type}"
                        )

                        continue

                    symbol_table = table_config["symbol_table"]
                    price_table = table_config["price_table"]
                    indicator_table = table_config["indicator_table"]

                    log(
                        f"▶ Fetching scanner data | "
                        f"asset_type={asset_type}"
                    )

                    # =====================================
                    # MAIN QUERY
                    # =====================================

                    query = sql.SQL("""

                        SELECT

                            -- =================================
                            -- SYMBOL INFORMATION
                            -- =================================

                            sym.symbol AS symbol_name,

                            -- =================================
                            -- SIGNAL INFORMATION
                            -- =================================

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

                            -- =================================
                            -- LATEST DAILY PRICE
                            -- =================================

                            dp.date AS daily_date,
                            dp.open AS daily_open,
                            dp.high AS daily_high,
                            dp.low AS daily_low,
                            dp.close AS daily_close,
                            dp.volume AS daily_volume,
                            dp.pct_price_change AS daily_pct_change,

                            -- =================================
                            -- LATEST DAILY INDICATORS
                            -- =================================

                            di.sma_20 AS daily_sma_20,

                            -- =================================
                            -- LATEST WEEKLY PRICE
                            -- =================================

                            wp.date AS weekly_date,
                            wp.open AS weekly_open,
                            wp.high AS weekly_high,
                            wp.low AS weekly_low,
                            wp.close AS weekly_close,
                            wp.volume AS weekly_volume,
                            wp.pct_price_change AS weekly_pct_change,

                            -- =================================
                            -- LATEST WEEKLY INDICATORS
                            -- =================================

                            wi.sma_20 AS weekly_sma_20

                        FROM scanner_signals s

                        -- =====================================
                        -- SYMBOL TABLE
                        -- =====================================

                        LEFT JOIN {} sym
                            ON sym.symbol_id = s.symbol_id

                        -- =====================================
                        -- LATEST DAILY PRICE
                        -- =====================================

                        LEFT JOIN LATERAL (

                            SELECT
                                date,
                                open,
                                high,
                                low,
                                close,
                                volume,
                                pct_price_change

                            FROM {}

                            WHERE
                                symbol_id = s.symbol_id
                                AND timeframe = '1d'

                            ORDER BY date DESC

                            LIMIT 1

                        ) dp ON TRUE

                        -- =====================================
                        -- LATEST DAILY INDICATORS
                        -- =====================================

                        LEFT JOIN LATERAL (

                            SELECT
                                sma_20

                            FROM {}

                            WHERE
                                symbol_id = s.symbol_id
                                AND timeframe = '1d'

                            ORDER BY date DESC

                            LIMIT 1

                        ) di ON TRUE

                        -- =====================================
                        -- LATEST WEEKLY PRICE
                        -- =====================================

                        LEFT JOIN LATERAL (

                            SELECT
                                date,
                                open,
                                high,
                                low,
                                close,
                                volume,
                                pct_price_change

                            FROM {}

                            WHERE
                                symbol_id = s.symbol_id
                                AND timeframe = '1wk'

                            ORDER BY date DESC

                            LIMIT 1

                        ) wp ON TRUE

                        -- =====================================
                        -- LATEST WEEKLY INDICATORS
                        -- =====================================

                        LEFT JOIN LATERAL (

                            SELECT
                                sma_20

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
                            sym.symbol ASC;

                    """).format(

                        sql.Identifier(symbol_table),
                        sql.Identifier(price_table),
                        sql.Identifier(indicator_table),
                        sql.Identifier(price_table),
                        sql.Identifier(indicator_table),

                    )

                    cur.execute(
                        query,
                        (asset_type,)
                    )

                    rows = cur.fetchall()

                    results.extend(
                        dict(row)
                        for row in rows
                    )

                    log(
                        f"✅ Fetched {len(rows)} scanner records "
                        f"for {asset_type}"
                    )

        # =============================================
        # CREATE DATAFRAME
        # =============================================

        df = pd.DataFrame(results)

        if df.empty:

            log("No scanner records available")

            return df

        # =============================================
        # NORMALIZE SIGNAL DATE
        # =============================================

        df["signal_date"] = pd.to_datetime(
            df["signal_date"],
            errors="coerce"
        )

        # =============================================
        # EXTRACT SIGNAL YEAR
        # =============================================

        df["signal_year"] = (
            df["signal_date"]
            .dt.year
            .astype("Int64")
        )

        # =============================================
        # CLASSIFY CURRENT PRICE POSITION
        # =============================================

        df = _classify_price_position(df)

        # =============================================
        # SORT ALL SIGNALS DESCENDING
        # =============================================

        df = df.sort_values(
            by=[
                "signal_date",
                "symbol_name"
            ],
            ascending=[
                False,
                True
            ],
            na_position="last"
        ).reset_index(drop=True)

        # =============================================
        # LOG SUMMARY
        # =============================================

        position_counts = (
            df["price_position"]
            .value_counts()
            .to_dict()
        )

        log(
            f"✅ Scanner data enrichment completed | "
            f"total={len(df)} | "
            f"positions={position_counts}"
        )

        return df

    except Exception as e:

        log(
            f"❌ Failed to fetch enriched scanner signals: {e}"
        )

        raise


# =========================================================
