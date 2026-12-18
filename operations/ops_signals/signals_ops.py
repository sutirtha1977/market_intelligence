
# operations/ops_signals/signals_ops.py

import streamlit as st
import pandas as pd

from services.signals.signals_data_service import (
    fetch_scanner_signals_with_latest_data,
)

from config.db_config import ASSET_CHOICE_MAP
from config.logger import log


# =========================================================
# LOAD SCANNER SIGNALS
# =========================================================

def _load_scanner_signals(asset_type):

    try:

        # Obtain database connection using the project's
        # existing database connection utility.

        from database.connection import get_db_connection

        conn = get_db_connection()

        try:

            with conn.cursor() as cur:

                records = fetch_scanner_signals_with_latest_data(
                    cur,
                    asset_type,
                )

            return pd.DataFrame(records)

        finally:

            conn.close()

    except Exception as e:

        log(f"ERROR loading scanner signals: {e}")
        raise


# =========================================================
# MAIN DISPLAY
# =========================================================

def handle_signals_operations():

    try:

        # -------------------------------------------------
        # ASSET TYPE SELECTION
        # -------------------------------------------------

        asset_options = list(ASSET_CHOICE_MAP.keys())

        selected_asset = st.selectbox(
            "Asset Type",
            asset_options,
            key="signals_asset_type",
        )

        asset_type = ASSET_CHOICE_MAP[selected_asset]

        # -------------------------------------------------
        # LOAD DATA
        # -------------------------------------------------

        with st.spinner("Loading scanner signals..."):

            df = _load_scanner_signals(asset_type)

        # -------------------------------------------------
        # DISPLAY DATAFRAME
        # -------------------------------------------------

        if df.empty:

            st.info("No scanner signals found.")

            return

        st.dataframe(
            df,
            width="stretch",
            hide_index=True,
            alt="Stored scanner signals",
        )

    except Exception as e:

        log(f"Scanner Signals Display Error: {e}")

        st.error(
            f"Unable to load scanner signals: {e}"
        )
