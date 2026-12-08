
import streamlit as st

from services.signals.signals_data_service import (
    fetch_scanner_signals_with_latest_data,
)


# =========================================================
# DISPLAY SCANNER SIGNALS
# =========================================================

def handle_signals_operations():

    st.subheader("Scanner Signals")

    if st.button("Refresh Signals", type="primary"):

        st.cache_data.clear()

    try:

        with st.spinner("Loading scanner signals..."):

            df = fetch_scanner_signals_with_latest_data()

        if df.empty:

            st.info("No scanner signals found.")
            return

        st.caption(f"Total signals: {len(df):,}")

        st.dataframe(
            df,
            width="stretch",
            hide_index=True,
        )

    except Exception as e:

        st.error(f"Unable to load scanner signals: {e}")
