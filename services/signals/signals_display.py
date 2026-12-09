
# services/signals/signals_display.py

import streamlit as st
import pandas as pd

from services.signals.signals_data_service import (
    fetch_scanner_signals_with_latest_data,
)


# =========================================================
# CONFIGURATION
# =========================================================

POSITION_ABOVE = "Above Weekly High"
POSITION_WITHIN = "Within Weekly Range"
POSITION_BELOW = "Below Weekly Low"
POSITION_UNAVAILABLE = "Unavailable"

PRICE_POSITIONS = [
    POSITION_ABOVE,
    POSITION_WITHIN,
    POSITION_BELOW,
    POSITION_UNAVAILABLE,
]


# =========================================================
# DISPLAY COLUMNS
# =========================================================

DISPLAY_COLUMNS = [

    "symbol_name",
    "signal_date",
    "timeframe",

    "daily_close",

    "signal_week_high",
    "signal_week_low",

    "price_position",

    "distance_from_week_high_pct",
    "distance_from_week_low_pct",

    "daily_sma_20",

    "weekly_close",
    "weekly_sma_20",

    "pct_price_change",

    "associated_index",

]


# =========================================================
# LOAD SIGNALS
# =========================================================

@st.cache_data(
    ttl=300,
    show_spinner=False
)
def _load_scanner_signals():

    return fetch_scanner_signals_with_latest_data()


# =========================================================
# FILTER OPTIONS
# =========================================================

def _filter_options(df, column):

    values = (
        df[column]
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )

    return ["All"] + sorted(values)


# =========================================================
# APPLY FILTER
# =========================================================

def _apply_filter(
    df,
    column,
    selected
):

    if selected != "All":

        df = df[
            df[column].astype(str) == selected
        ]

    return df


# =========================================================
# SUMMARY METRICS
# =========================================================

def _display_summary(df):

    total = len(df)

    above = (
        df["price_position"] == POSITION_ABOVE
    ).sum()

    within = (
        df["price_position"] == POSITION_WITHIN
    ).sum()

    below = (
        df["price_position"] == POSITION_BELOW
    ).sum()

    unavailable = (
        df["price_position"] == POSITION_UNAVAILABLE
    ).sum()

    c1, c2, c3, c4, c5 = st.columns(5)

    c1.metric(
        "Total Signals",
        f"{total:,}"
    )

    c2.metric(
        "Above Week High",
        f"{above:,}",
        delta=None
    )

    c3.metric(
        "Within Range",
        f"{within:,}"
    )

    c4.metric(
        "Below Week Low",
        f"{below:,}"
    )

    c5.metric(
        "Unavailable",
        f"{unavailable:,}"
    )


# =========================================================
# SIGNAL TABLE
# =========================================================

def _display_signal_table(df):

    if df.empty:

        st.info("No signals available.")

        return

    display_df = df.copy()

    # -----------------------------------------------------
    # DATE FORMATTING
    # -----------------------------------------------------

    display_df["signal_date"] = (
        pd.to_datetime(
            display_df["signal_date"],
            errors="coerce"
        )
        .dt.date
    )

    display_df = display_df.reindex(
        columns=DISPLAY_COLUMNS
    )

    # -----------------------------------------------------
    # SORT DESCENDING
    # -----------------------------------------------------

    display_df = display_df.sort_values(
        by="signal_date",
        ascending=False,
        na_position="last"
    )

    # -----------------------------------------------------
    # DISPLAY
    # -----------------------------------------------------

    st.dataframe(

        display_df,

        width="stretch",

        hide_index=True,

        column_config={

            "symbol_name": st.column_config.TextColumn(
                "Symbol",
                width="medium"
            ),

            "signal_date": st.column_config.DateColumn(
                "Signal Date",
                format="YYYY-MM-DD"
            ),

            "timeframe": st.column_config.TextColumn(
                "Timeframe",
                width="small"
            ),

            "daily_close": st.column_config.NumberColumn(
                "Daily Close",
                format="%.2f"
            ),

            "signal_week_high": (
                st.column_config.NumberColumn(
                    "Signal Week High",
                    format="%.2f"
                )
            ),

            "signal_week_low": (
                st.column_config.NumberColumn(
                    "Signal Week Low",
                    format="%.2f"
                )
            ),

            "price_position": (
                st.column_config.TextColumn(
                    "Price Position",
                    width="medium"
                )
            ),

            "distance_from_week_high_pct": (
                st.column_config.NumberColumn(
                    "Dist. Week High %",
                    format="%.2f%%"
                )
            ),

            "distance_from_week_low_pct": (
                st.column_config.NumberColumn(
                    "Dist. Week Low %",
                    format="%.2f%%"
                )
            ),

            "daily_sma_20": (
                st.column_config.NumberColumn(
                    "Daily SMA 20",
                    format="%.2f"
                )
            ),

            "weekly_close": (
                st.column_config.NumberColumn(
                    "Weekly Close",
                    format="%.2f"
                )
            ),

            "weekly_sma_20": (
                st.column_config.NumberColumn(
                    "Weekly SMA 20",
                    format="%.2f"
                )
            ),

            "pct_price_change": (
                st.column_config.NumberColumn(
                    "Signal % Change",
                    format="%.2f%%"
                )
            ),

            "associated_index": (
                st.column_config.TextColumn(
                    "Associated Index"
                )
            ),

        }

    )


# =========================================================
# PRICE POSITION SUMMARY
# =========================================================

def _display_position_summary(df):

    counts = (
        df["price_position"]
        .value_counts()
    )

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Above Weekly High",
        int(counts.get(POSITION_ABOVE, 0))
    )

    c2.metric(
        "Within Weekly Range",
        int(counts.get(POSITION_WITHIN, 0))
    )

    c3.metric(
        "Below Weekly Low",
        int(counts.get(POSITION_BELOW, 0))
    )

    c4.metric(
        "Unavailable",
        int(counts.get(POSITION_UNAVAILABLE, 0))
    )


# =========================================================
# HIERARCHICAL SIGNAL DISPLAY
# YEAR -> SCANNER TYPE -> ASSET TYPE -> SIGNALS
# =========================================================

def _display_hierarchical_signals(df):

    if df.empty:

        st.info(
            "No signals match the selected criteria."
        )

        return

    years = sorted(
        df["signal_year"]
        .dropna()
        .unique(),
        reverse=True
    )

    for year in years:

        year_df = df[
            df["signal_year"] == year
        ].copy()

        with st.expander(

            f"📅 {year}  |  "
            f"{len(year_df):,} Signals",

            expanded=True

        ):

            scanner_types = sorted(
                year_df["scanner_type"]
                .dropna()
                .unique()
            )

            for scanner_type in scanner_types:

                scanner_df = year_df[
                    year_df["scanner_type"] == scanner_type
                ].copy()

                with st.expander(

                    f"🔎 {scanner_type}  |  "
                    f"{len(scanner_df):,} Signals",

                    expanded=True

                ):

                    asset_types = sorted(
                        scanner_df["asset_type"]
                        .dropna()
                        .unique()
                    )

                    for asset_type in asset_types:

                        asset_df = scanner_df[
                            scanner_df["asset_type"] == asset_type
                        ].copy()

                        asset_df = asset_df.sort_values(
                            "signal_date",
                            ascending=False
                        )

                        with st.expander(

                            f"📊 {asset_type}  |  "
                            f"{len(asset_df):,} Signals",

                            expanded=False

                        ):

                            _display_position_summary(
                                asset_df
                            )

                            st.divider()

                            _display_signal_table(
                                asset_df
                            )


# =========================================================
# MAIN DISPLAY FUNCTION
# =========================================================

def handle_signals_operations():

    # -----------------------------------------------------
    # PAGE HEADER
    # -----------------------------------------------------

    st.subheader("Scanner Signals")

    # -----------------------------------------------------
    # REFRESH
    # -----------------------------------------------------

    col1, col2 = st.columns(
        [1, 5]
    )

    with col1:

        if st.button(
            "🔄 Refresh Signals",
            type="primary",
            key="refresh_scanner_signals"
        ):

            _load_scanner_signals.clear()

            st.rerun()

    # -----------------------------------------------------
    # FETCH DATA
    # -----------------------------------------------------

    try:

        with st.spinner(
            "Loading scanner signals..."
        ):

            df = _load_scanner_signals()

        if df.empty:

            st.info(
                "No scanner signals found."
            )

            return

        # -------------------------------------------------
        # NORMALIZE DATA
        # -------------------------------------------------

        df = df.copy()

        df["signal_date"] = pd.to_datetime(
            df["signal_date"],
            errors="coerce"
        )

        df["signal_year"] = (
            df["signal_date"]
            .dt.year
            .astype("Int64")
        )

        # Ensure classification exists.
        df["price_position"] = (
            df["price_position"]
            .fillna(POSITION_UNAVAILABLE)
        )

        # -------------------------------------------------
        # SELECTION CRITERIA
        # -------------------------------------------------

        st.divider()

        st.markdown(
            "### Selection Criteria"
        )

        c1, c2, c3, c4 = st.columns(4)

        with c1:

            selected_year = st.selectbox(
                "Signal Year",
                _filter_options(
                    df,
                    "signal_year"
                ),
                key="signal_year_filter"
            )

        with c2:

            selected_scanner = st.selectbox(
                "Scanner Type",
                _filter_options(
                    df,
                    "scanner_type"
                ),
                key="signal_scanner_filter"
            )

        with c3:

            selected_asset = st.selectbox(
                "Asset Type",
                _filter_options(
                    df,
                    "asset_type"
                ),
                key="signal_asset_filter"
            )

        with c4:

            selected_position = st.selectbox(
                "Current Price Position",
                ["All"] + PRICE_POSITIONS,
                key="signal_position_filter"
            )

        # -------------------------------------------------
        # APPLY FILTERS
        # -------------------------------------------------

        filtered_df = df.copy()

        filtered_df = _apply_filter(
            filtered_df,
            "signal_year",
            selected_year
        )

        filtered_df = _apply_filter(
            filtered_df,
            "scanner_type",
            selected_scanner
        )

        filtered_df = _apply_filter(
            filtered_df,
            "asset_type",
            selected_asset
        )

        filtered_df = _apply_filter(
            filtered_df,
            "price_position",
            selected_position
        )

        filtered_df = filtered_df.sort_values(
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

        # -------------------------------------------------
        # OVERVIEW
        # -------------------------------------------------

        st.divider()

        st.markdown(
            "### Signal Overview"
        )

        _display_summary(
            filtered_df
        )

        st.caption(
            f"Showing {len(filtered_df):,} signals "
            f"out of {len(df):,} total signals"
        )

        # -------------------------------------------------
        # POSITION TABS
        # -------------------------------------------------

        st.divider()

        st.markdown(
            "### Signal Classification"
        )

        tab_all, tab_above, tab_within, tab_below, tab_unavailable = (
            st.tabs([
                "All Signals",
                "🟢 Above Weekly High",
                "🔵 Within Weekly Range",
                "🔴 Below Weekly Low",
                "⚪ Unavailable",
            ])
        )

        tab_config = [
            (tab_all, "All", "All Signals"),
            (tab_above, POSITION_ABOVE, "Above Weekly High"),
            (tab_within, POSITION_WITHIN, "Within Weekly Range"),
            (tab_below, POSITION_BELOW, "Below Weekly Low"),
            (tab_unavailable, POSITION_UNAVAILABLE, "Unavailable"),
        ]

        # -------------------------------------------------
        # DISPLAY EACH TAB
        # -------------------------------------------------

        for tab, position, label in tab_config:

            with tab:

                if position == "All":

                    tab_df = filtered_df.copy()

                else:

                    tab_df = filtered_df[
                        filtered_df["price_position"] == position
                    ].copy()

                tab_df = tab_df.sort_values(
                    by=[
                        "signal_date",
                        "symbol_name"
                    ],
                    ascending=[
                        False,
                        True
                    ],
                    na_position="last"
                )

                st.caption(
                    f"{label}: {len(tab_df):,} signals"
                )

                if tab_df.empty:

                    st.info(
                        f"No {label.lower()} found."
                    )

                    continue

                _display_hierarchical_signals(
                    tab_df
                )

    except Exception as e:

        st.error(
            f"Unable to load scanner signals: {e}"
        )

        log_error = str(e)

        from config.logger import log

        log(
            f"❌ Scanner Signals Display Failed: "
            f"{log_error}"
        )


# =========================================================
