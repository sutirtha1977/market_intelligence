
# # services/scanners/common/scanner_signal_engine.py

# import traceback

# import pandas as pd
# from psycopg2.extras import execute_values

# from database.connection import get_db_connection_cm
# from config.logger import log


# BATCH_SIZE = 1000

# VALID_SCANNER_BIASES = {"Buy", "Sell"}


# def save_scanner_signals(
#     df: pd.DataFrame,
#     asset_type: str,
#     scanner_name: str,
#     scanner_bias: str
# ) -> int:
#     """
#     Save scanner signals into the unified scanner_signals table.

#     Uses UPSERT to insert new signals or update existing signals.

#     Args:
#         df: Scanner results DataFrame.
#         asset_type: Asset table identifier.
#         scanner_name: Name of the scanner.
#         scanner_bias: Signal direction (Buy or Sell).

#     Returns:
#         Number of records processed.
#     """

#     if df is None or df.empty:
#         log(
#             f"No signals to save: "
#             f"{asset_type} / {scanner_name}"
#         )
#         return 0

#     # --------------------------------------------------
#     # VALIDATE SCANNER BIAS
#     # --------------------------------------------------

#     scanner_bias = str(scanner_bias).strip().capitalize()

#     if scanner_bias not in VALID_SCANNER_BIASES:
#         raise ValueError(
#             f"Invalid scanner_bias: {scanner_bias}. "
#             f"Expected 'Buy' or 'Sell'."
#         )

#     # --------------------------------------------------
#     # REQUIRED COLUMNS
#     # --------------------------------------------------

#     required_columns = [
#         "symbol_id",
#         "signal_date",
#         "signal_timeframe",
#         "signal_open",
#         "signal_high",
#         "signal_low",
#         "signal_close",
#         "signal_pct_price_change",
#         "marketcap",
#         "sector"
#     ]

#     missing_columns = [
#         column
#         for column in required_columns
#         if column not in df.columns
#     ]

#     if missing_columns:
#         raise ValueError(
#             f"Missing scanner signal columns: {missing_columns}"
#         )

#     try:

#         # --------------------------------------------------
#         # PREPARE DATAFRAME
#         # --------------------------------------------------

#         signals = df[required_columns].copy()

#         signals["signal_date"] = pd.to_datetime(
#             signals["signal_date"],
#             errors="coerce"
#         ).dt.date

#         signals["symbol_id"] = pd.to_numeric(
#             signals["symbol_id"],
#             errors="coerce"
#         )

#         numeric_columns = [
#             "signal_open",
#             "signal_high",
#             "signal_low",
#             "signal_close",
#             "signal_pct_price_change",
#             "marketcap"
#         ]

#         for column in numeric_columns:
#             signals[column] = pd.to_numeric(
#                 signals[column],
#                 errors="coerce"
#             )

#         # --------------------------------------------------
#         # VALIDATE REQUIRED FIELDS
#         # --------------------------------------------------

#         signals.dropna(
#             subset=[
#                 "symbol_id",
#                 "signal_date",
#                 "signal_timeframe"
#             ]
#         )

#         signals["symbol_id"] = (
#             signals["symbol_id"].astype("int64")
#         )

#         signals["signal_timeframe"] = (
#             signals["signal_timeframe"].astype(str)
#         )

#         signals["sector"] = (
#             signals["sector"]
#             .fillna("")
#             .astype(str)
#         )

#         # --------------------------------------------------
#         # REMOVE DUPLICATE PRIMARY KEYS
#         # --------------------------------------------------

#         signals.drop_duplicates(
#             subset=[
#                 "symbol_id",
#                 "signal_date",
#                 "signal_timeframe"
#             ],
#             keep="last"
#         )

#         if signals.empty:
#             log(
#                 f"No valid signals to save: "
#                 f"{asset_type} / {scanner_name}"
#             )
#             return 0

#         # --------------------------------------------------
#         # CONVERT NaN / NaT TO POSTGRESQL NULL
#         # --------------------------------------------------

#         def clean_value(value):
#             if pd.isna(value):
#                 return None
#             return value

#         # --------------------------------------------------
#         # PREPARE INSERT VALUES
#         # --------------------------------------------------

#         values = []

#         for _, row in signals.iterrows():

#             values.append((
#                 asset_type,
#                 scanner_name,
#                 scanner_bias,
#                 int(row["symbol_id"]),
#                 row["signal_date"],
#                 row["signal_timeframe"],
#                 clean_value(row["signal_open"]),
#                 clean_value(row["signal_high"]),
#                 clean_value(row["signal_low"]),
#                 clean_value(row["signal_close"]),
#                 clean_value(row["signal_pct_price_change"]),
#                 clean_value(row["marketcap"]),
#                 row["sector"]
#             ))

#         # --------------------------------------------------
#         # UPSERT
#         # --------------------------------------------------

#         insert_sql = """
#             INSERT INTO public.scanner_signals (
#                 asset_type,
#                 scanner_name,
#                 scanner_bias,
#                 symbol_id,
#                 signal_date,
#                 signal_timeframe,
#                 signal_open,
#                 signal_high,
#                 signal_low,
#                 signal_close,
#                 signal_pct_price_change,
#                 marketcap,
#                 sector
#             )
#             VALUES %s

#             ON CONFLICT (
#                 asset_type,
#                 scanner_name,
#                 symbol_id,
#                 signal_date,
#                 signal_timeframe
#             )

#             DO UPDATE SET

#                 scanner_bias = EXCLUDED.scanner_bias,

#                 signal_open = EXCLUDED.signal_open,
#                 signal_high = EXCLUDED.signal_high,
#                 signal_low = EXCLUDED.signal_low,
#                 signal_close = EXCLUDED.signal_close,
#                 signal_pct_price_change =
#                     EXCLUDED.signal_pct_price_change,
#                 marketcap = EXCLUDED.marketcap,
#                 sector = EXCLUDED.sector
#         """

#         # --------------------------------------------------
#         # SAVE IN BATCHES
#         # --------------------------------------------------

#         with get_db_connection_cm() as conn:

#             with conn.cursor() as cur:

#                 execute_values(
#                     cur,
#                     insert_sql,
#                     values,
#                     page_size=BATCH_SIZE
#                 )

#             conn.commit()

#         log(
#             f"✅ Saved {len(values)} signals | "
#             f"Asset: {asset_type} | "
#             f"Scanner: {scanner_name} | "
#             f"Bias: {scanner_bias}"
#         )

#         return len(values)

#     except Exception as e:

#         log(
#             f"❌ Failed saving scanner signals | "
#             f"Asset: {asset_type} | "
#             f"Scanner: {scanner_name} | "
#             f"Bias: {scanner_bias} | "
#             f"Error: {e}"
#         )

#         log(traceback.format_exc())

#         raise
# services/scanners/common/scanner_signal_engine.py

import traceback

import pandas as pd
from psycopg2.extras import execute_values

from database.connection import get_db_connection_cm
from config.logger import log


BATCH_SIZE = 1000

VALID_SCANNER_BIASES = {"Buy", "Sell"}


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

    required_columns = [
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
        "sector"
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
        # PREPARE DATAFRAME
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
            "signal_open",
            "signal_high",
            "signal_low",
            "signal_close",
            "signal_pct_price_change",
            "marketcap"
        ]

        for column in numeric_columns:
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

        def clean_value(value):
            if pd.isna(value):
                return None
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
                int(row["symbol_id"]),
                row["symbol"],
                row["signal_date"],
                row["signal_timeframe"],
                clean_value(row["signal_open"]),
                clean_value(row["signal_high"]),
                clean_value(row["signal_low"]),
                clean_value(row["signal_close"]),
                clean_value(row["signal_pct_price_change"]),
                clean_value(row["marketcap"]),
                row["sector"]
            ))

        # --------------------------------------------------
        # UPSERT
        # --------------------------------------------------

        insert_sql = """
            INSERT INTO public.scanner_signals (
                asset_type,
                scanner_name,
                scanner_bias,
                symbol_id,
                symbol,
                signal_date,
                signal_timeframe,
                signal_open,
                signal_high,
                signal_low,
                signal_close,
                signal_pct_price_change,
                marketcap,
                sector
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

                scanner_bias = EXCLUDED.scanner_bias,
                symbol = EXCLUDED.symbol,

                signal_open = EXCLUDED.signal_open,
                signal_high = EXCLUDED.signal_high,
                signal_low = EXCLUDED.signal_low,
                signal_close = EXCLUDED.signal_close,
                signal_pct_price_change =
                    EXCLUDED.signal_pct_price_change,
                marketcap = EXCLUDED.marketcap,
                sector = EXCLUDED.sector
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