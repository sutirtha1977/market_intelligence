# services/scanners/common/scanner_signal_engine.py

import traceback

import pandas as pd
from psycopg2.extras import execute_values

from database.connection import get_db_connection_cm
from config.logger import log


BATCH_SIZE = 1000

VALID_SCANNER_BIASES = {"Buy", "Sell"}

REQUIRED_SIGNAL_COLUMNS = [
    "symbol_id",
    "symbol",
    "signal_date",
    "signal_timeframe",
    "signal_open",
    "signal_high",
    "signal_low",
    "signal_close",
    "signal_pct_price_change",
    "marketcap",
    "sector",
]

OPTIONAL_SIGNAL_COLUMNS = [
    "signal_volume",
    "signal_sma_20",
    "signal_sma_50",
    "signal_sma_100",
    "signal_sma_200",
    "signal_rsi_3",
    "signal_rsi_9",
    "signal_rsi_10_ema_21",
    "signal_ema_rsi_9_3",
    "signal_wma_rsi_9_21",
    "signal_bb_upper",
    "signal_bb_middle",
    "signal_bb_lower",
    "signal_ce_long_stop",
    "signal_ce_short_stop",
    "signal_ce_direction",
    "signal_ce_buy_signal",
    "signal_ce_sell_signal",
    "signal_rs",
    "signal_rs_ma",
    "signal_rs_slope",
    "signal_rs_ma_rising",
    "signal_rs_ma_falling",
    "signal_obv",
    "signal_obv_sma_21",
]

NUMERIC_SIGNAL_COLUMNS = [
    "signal_open",
    "signal_high",
    "signal_low",
    "signal_close",
    "signal_pct_price_change",
    "marketcap",
    "signal_volume",
    "signal_sma_20",
    "signal_sma_50",
    "signal_sma_100",
    "signal_sma_200",
    "signal_rsi_3",
    "signal_rsi_9",
    "signal_rsi_10_ema_21",
    "signal_ema_rsi_9_3",
    "signal_wma_rsi_9_21",
    "signal_bb_upper",
    "signal_bb_middle",
    "signal_bb_lower",
    "signal_ce_long_stop",
    "signal_ce_short_stop",
    "signal_ce_direction",
    "signal_rs",
    "signal_rs_ma",
    "signal_rs_slope",
    "signal_obv",
    "signal_obv_sma_21",
]

INTEGER_SIGNAL_COLUMNS = {
    "marketcap",
    "signal_volume",
    "signal_ce_direction",
}


def save_scanner_signals(
    df: pd.DataFrame,
    asset_type: str,
    scanner_name: str,
    scanner_bias: str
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
            f"{asset_type} / {scanner_name}"
        )
        return 0

    # --------------------------------------------------
    # VALIDATE SCANNER BIAS
    # --------------------------------------------------

    scanner_bias = str(scanner_bias).strip().capitalize()

    if scanner_bias not in VALID_SCANNER_BIASES:
        raise ValueError(
            f"Invalid scanner_bias: {scanner_bias}. "
            f"Expected 'Buy' or 'Sell'."
        )

    # --------------------------------------------------
    # REQUIRED COLUMNS
    # --------------------------------------------------

    missing_columns = [
        column
        for column in REQUIRED_SIGNAL_COLUMNS
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing scanner signal columns: {missing_columns}"
        )

    try:

        # --------------------------------------------------
        # PREPARE DATAFRAME
        # --------------------------------------------------

        signal_columns = (
            REQUIRED_SIGNAL_COLUMNS + OPTIONAL_SIGNAL_COLUMNS
        )
        signals = df.reindex(columns=signal_columns).copy()

        signals["signal_date"] = pd.to_datetime(
            signals["signal_date"],
            errors="coerce"
        ).dt.date

        signals["symbol_id"] = pd.to_numeric(
            signals["symbol_id"],
            errors="coerce"
        )

        for column in NUMERIC_SIGNAL_COLUMNS:
            signals[column] = pd.to_numeric(
                signals[column],
                errors="coerce"
            )

        # --------------------------------------------------
        # VALIDATE REQUIRED FIELDS
        # --------------------------------------------------

        signals.dropna(
            subset=[
                "symbol_id",
                "symbol",
                "signal_date",
                "signal_timeframe"
            ],
            inplace=True
        )

        signals["symbol_id"] = (
            signals["symbol_id"].astype("int64")
        )

        signals["symbol"] = (
            signals["symbol"].astype(str).str.strip()
        )

        signals["signal_timeframe"] = (
            signals["signal_timeframe"].astype(str)
        )

        signals["sector"] = (
            signals["sector"]
            .fillna("")
            .astype(str)
        )

        # --------------------------------------------------
        # REMOVE DUPLICATE PRIMARY KEYS
        # --------------------------------------------------

        signals.drop_duplicates(
            subset=[
                "symbol_id",
                "signal_date",
                "signal_timeframe"
            ],
            keep="last",
            inplace=True
        )

        if signals.empty:
            log(
                f"No valid signals to save: "
                f"{asset_type} / {scanner_name}"
            )
            return 0

        # --------------------------------------------------
        # CONVERT NaN / NaT TO POSTGRESQL NULL
        # --------------------------------------------------

        def clean_value(value, column):
            if pd.isna(value):
                return None
            if column in INTEGER_SIGNAL_COLUMNS:
                integer_value = int(value)
                if integer_value != value:
                    raise ValueError(
                        f"Expected an integer value for {column}, got {value}"
                    )
                return integer_value
            return value

        # --------------------------------------------------
        # PREPARE INSERT VALUES
        # --------------------------------------------------

        values = []

        for _, row in signals.iterrows():
            values.append((
                asset_type,
                scanner_name,
                scanner_bias,
                *(
                    int(row["symbol_id"])
                    if column == "symbol_id"
                    else clean_value(row[column], column)
                    for column in signal_columns
                )
            ))

        # --------------------------------------------------
        # UPSERT
        # --------------------------------------------------

        db_columns = [
            "asset_type",
            "scanner_name",
            "scanner_bias",
            *signal_columns,
        ]
        insert_columns = ",\n                ".join(db_columns)
        update_columns = ",\n                ".join(
            f"{column} = EXCLUDED.{column}"
            for column in db_columns
            if column not in {
                "asset_type",
                "scanner_name",
                "symbol_id",
                "signal_date",
                "signal_timeframe",
            }
        )

        insert_sql = f"""
            INSERT INTO public.scanner_signals (
                {insert_columns}
            )
            VALUES %s

            ON CONFLICT (
                asset_type,
                scanner_name,
                symbol_id,
                signal_date,
                signal_timeframe
            )

            DO UPDATE SET

                {update_columns}
        """

        # --------------------------------------------------
        # SAVE IN BATCHES
        # --------------------------------------------------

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
            f"Scanner: {scanner_name} | "
            f"Bias: {scanner_bias}"
        )

        return len(values)

    except Exception as e:

        log(
            f"❌ Failed saving scanner signals | "
            f"Asset: {asset_type} | "
            f"Scanner: {scanner_name} | "
            f"Bias: {scanner_bias} | "
            f"Error: {e}"
        )

        log(traceback.format_exc())

        raise