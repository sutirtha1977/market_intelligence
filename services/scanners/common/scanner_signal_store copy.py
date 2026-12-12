
import traceback

import pandas as pd
from psycopg2.extras import execute_values

from database.connection import get_db_connection_cm
from config.logger import log


BATCH_SIZE = 1000


def save_scanner_signals(
    df: pd.DataFrame,
    asset_type: str,
    scanner_type: str
) -> int:
    """
    Save scanner signals into the unified scanner_signals table.

    Uses UPSERT to insert new signals or update existing signals.

    Returns:
        Number of records processed.
    """

    if df is None or df.empty:
        log(
            f"No signals to save: "
            f"{asset_type} / {scanner_type}"
        )
        return 0

    required_columns = [
        "symbol_id",
        "signal_date",
        "timeframe",
        "signal_week_open",
        "signal_week_high",
        "signal_week_low",
        "signal_week_close",
        "pct_price_change",
        "associated_index"
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing scanner signal columns: {missing_columns}"
        )

    try:

        # --------------------------------------------------
        # Prepare DataFrame
        # --------------------------------------------------

        signals = df[required_columns].copy()

        signals["signal_date"] = pd.to_datetime(
            signals["signal_date"],
            errors="coerce"
        ).dt.date

        signals["symbol_id"] = pd.to_numeric(
            signals["symbol_id"],
            errors="coerce"
        )

        numeric_columns = [
            "signal_week_open",
            "signal_week_high",
            "signal_week_low",
            "signal_week_close",
            "pct_price_change"
        ]

        for column in numeric_columns:
            signals[column] = pd.to_numeric(
                signals[column],
                errors="coerce"
            )

        # --------------------------------------------------
        # Validate required fields
        # --------------------------------------------------

        signals.dropna(
            subset=[
                "symbol_id",
                "signal_date",
                "timeframe"
            ],
            inplace=True
        )

        signals["symbol_id"] = signals["symbol_id"].astype(int)

        signals["timeframe"] = (
            signals["timeframe"].astype(str)
        )

        # associated_index is NOT NULL in database.
        signals["associated_index"] = (
            signals["associated_index"]
            .fillna("")
            .astype(str)
        )

        # --------------------------------------------------
        # Remove duplicate primary keys
        # --------------------------------------------------

        signals.drop_duplicates(
            subset=[
                "symbol_id",
                "signal_date",
                "timeframe"
            ],
            keep="last",
            inplace=True
        )

        if signals.empty:
            log(
                f"No valid signals to save: "
                f"{asset_type} / {scanner_type}"
            )
            return 0

        # --------------------------------------------------
        # Convert NaN / NaT to PostgreSQL NULL
        # --------------------------------------------------

        def clean_value(value):
            if pd.isna(value):
                return None
            return value

        values = []

        for row in signals.itertuples(index=False):

            values.append((
                asset_type,
                scanner_type,
                int(row.symbol_id),
                row.signal_date,
                row.timeframe,
                clean_value(row.signal_week_open),
                clean_value(row.signal_week_high),
                clean_value(row.signal_week_low),
                clean_value(row.signal_week_close),
                clean_value(row.pct_price_change),
                row.associated_index
            ))

        # --------------------------------------------------
        # UPSERT
        # --------------------------------------------------

        insert_sql = """
            INSERT INTO scanner_signals (
                asset_type,
                scanner_type,
                symbol_id,
                signal_date,
                timeframe,
                signal_week_open,
                signal_week_high,
                signal_week_low,
                signal_week_close,
                pct_price_change,
                associated_index
            )
            VALUES %s

            ON CONFLICT (
                asset_type,
                scanner_type,
                symbol_id,
                signal_date,
                timeframe
            )

            DO UPDATE SET

                signal_week_open = EXCLUDED.signal_week_open,
                signal_week_high = EXCLUDED.signal_week_high,
                signal_week_low = EXCLUDED.signal_week_low,
                signal_week_close = EXCLUDED.signal_week_close,
                pct_price_change = EXCLUDED.pct_price_change,
                associated_index = EXCLUDED.associated_index
        """

        with get_db_connection_cm() as conn:

            with conn.cursor() as cur:

                execute_values(
                    cur,
                    insert_sql,
                    values,
                    page_size=BATCH_SIZE
                )

            conn.commit()

        log(
            f"✅ Saved {len(values)} signals | "
            f"Asset: {asset_type} | "
            f"Scanner: {scanner_type}"
        )

        return len(values)

    except Exception as e:

        log(
            f"❌ Failed saving scanner signals | "
            f"Asset: {asset_type} | "
            f"Scanner: {scanner_type} | "
            f"Error: {e}"
        )

        log(traceback.format_exc())

        raise
