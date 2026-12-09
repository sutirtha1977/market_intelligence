# operations/ops_signals/signals_ops.py
import streamlit as st
import pandas as pd

from services.signals.signals_data_service import (
    fetch_scanner_signals_with_latest_data,
)
from config.db_config import ASSET_CHOICE_MAP

# =========================================================
# CONSTANTS
# =========================================================

POSITION_ABOVE = "Above Weekly High"
POSITION_WITHIN = "Within Weekly Range"
POSITION_BELOW = "Below Weekly Low"
POSITION_UNAVAILABLE = "Unavailable"

SMA_ABOVE = "Above Daily SMA 20"
SMA_BELOW = "Below Daily SMA 20"
SMA_UNAVAILABLE = "SMA Unavailable"

SMA_NOT_APPLICABLE = "Not Applicable"

PRICE_POSITIONS = [
    POSITION_ABOVE,
    POSITION_BELOW,
    POSITION_WITHIN,
    POSITION_UNAVAILABLE,
]

SMA_POSITIONS = [
    SMA_ABOVE,
    SMA_BELOW,
    SMA_UNAVAILABLE,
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
    "daily_sma_position",

    "daily_sma_20",
    "weekly_sma_20",

    "distance_from_week_high_pct",
    "distance_from_week_low_pct",

    "pct_price_change",
    "associated_index",

]

SCANNER_DISPLAY_MAP = {
    "weekly": "Weekly",
    "momentum": "Momentum",
    "future_breakdown": "Future Breakdown",
}


def _get_scanner_display_name(scanner_type):
    return SCANNER_DISPLAY_MAP.get(
        str(scanner_type).lower(),
        scanner_type
    )

# =========================================================
# CACHED DATA LOADER
# =========================================================

@st.cache_data(
    ttl=300,
    show_spinner=False
)
def _load_scanner_signals():

    return fetch_scanner_signals_with_latest_data()


# =========================================================
# FILTER HELPERS
# =========================================================

def _filter_options(df, column):

    if column not in df.columns:
        return ["All"]

    values = (
        df[column]
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )

    return [
        "All"
    ] + sorted(
        values,
        reverse=(column == "signal_year")
    )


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

def _get_asset_display_name(asset_type):
    reverse_map = {
        table_name: display_name
        for display_name, table_name in ASSET_CHOICE_MAP.items()
    }

    return reverse_map.get(asset_type, asset_type)

# =========================================================
# NORMALIZE AND VALIDATE CLASSIFICATION DATA
# =========================================================

def _prepare_signal_data(df):

    if df.empty:
        return df

    df = df.copy()

    # -----------------------------------------------------
    # NORMALIZE SIGNAL DATE
    # -----------------------------------------------------

    df["signal_date"] = pd.to_datetime(
        df["signal_date"],
        errors="coerce"
    )

    # -----------------------------------------------------
    # SIGNAL YEAR
    # -----------------------------------------------------

    df["signal_year"] = (
        df["signal_date"]
        .dt.year
        .astype("Int64")
    )

    # -----------------------------------------------------
    # ENSURE REQUIRED NUMERIC COLUMNS
    # -----------------------------------------------------

    numeric_columns = [
        "daily_close",
        "signal_week_high",
        "signal_week_low",
        "daily_sma_20",
        "weekly_sma_20",
        "pct_price_change",
        "distance_from_week_high_pct",
        "distance_from_week_low_pct",
    ]

    for column in numeric_columns:

        if column not in df.columns:
            df[column] = pd.NA

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    # -----------------------------------------------------
    # VALIDATE PRICE POSITION
    #
    # Recalculate from current daily close and stored
    # signal-week high/low to avoid stale classifications.
    # -----------------------------------------------------

    close = df["daily_close"]
    week_high = df["signal_week_high"]
    week_low = df["signal_week_low"]

    valid_range = (
        close.notna()
        & week_high.notna()
        & week_low.notna()
        & (week_high >= week_low)
    )

    df["price_position"] = POSITION_UNAVAILABLE

    df.loc[
        valid_range & (close > week_high),
        "price_position"
    ] = POSITION_ABOVE

    df.loc[
        valid_range & (close < week_low),
        "price_position"
    ] = POSITION_BELOW

    df.loc[
        valid_range
        & (close >= week_low)
        & (close <= week_high),
        "price_position"
    ] = POSITION_WITHIN

    # -----------------------------------------------------
    # DAILY SMA POSITION
    #
    # Only applicable when price is within signal-week range.
    #
    # Daily Close >= Daily SMA 20:
    #     Above Daily SMA 20
    #
    # Daily Close < Daily SMA 20:
    #     Below Daily SMA 20
    # -----------------------------------------------------

    df["daily_sma_position"] = SMA_NOT_APPLICABLE

    within_range = (
        df["price_position"] == POSITION_WITHIN
    )

    df.loc[
        within_range,
        "daily_sma_position"
    ] = SMA_UNAVAILABLE

    valid_sma = (
        within_range
        & close.notna()
        & df["daily_sma_20"].notna()
    )

    df.loc[
        valid_sma & (close >= df["daily_sma_20"]),
        "daily_sma_position"
    ] = SMA_ABOVE

    df.loc[
        valid_sma & (close < df["daily_sma_20"]),
        "daily_sma_position"
    ] = SMA_BELOW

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

    # -----------------------------------------------------
    # NORMALIZE OPTIONAL DISPLAY COLUMNS
    # -----------------------------------------------------

    optional_columns = [
        "symbol_name",
        "timeframe",
        "asset_type",
        "scanner_type",
        "associated_index",
    ]

    for column in optional_columns:

        if column not in df.columns:
            df[column] = "Unknown"

    df["symbol_name"] = (
        df["symbol_name"]
        .fillna("Unknown")
        .astype(str)
    )

    df["asset_type"] = (
        df["asset_type"]
        .fillna("Unknown")
        .astype(str)
        .map(_get_asset_display_name)
    )

    df["scanner_type"] = (
        df["scanner_type"]
        .fillna("Unknown")
        .astype(str)
        .map(_get_scanner_display_name)
    )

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
        f"{above:,}"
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
# PRICE POSITION SUMMARY
# =========================================================

def _display_position_summary(df):

    counts = df["price_position"].value_counts()

    within_df = df[
        df["price_position"] == POSITION_WITHIN
    ]

    sma_above_count = (
        within_df["daily_sma_position"] == SMA_ABOVE
    ).sum()

    sma_below_count = (
        within_df["daily_sma_position"] == SMA_BELOW
    ).sum()

    sma_unavailable_count = (
        within_df["daily_sma_position"] == SMA_UNAVAILABLE
    ).sum()

    # -----------------------------------------------------
    # PRICE POSITION METRICS
    # -----------------------------------------------------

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

    # -----------------------------------------------------
    # WITHIN-RANGE SMA METRICS
    # -----------------------------------------------------

    st.caption(
        "Within Weekly Range — Daily SMA 20 Breakdown"
    )

    s1, s2, s3 = st.columns(3)

    s1.metric(
        "Above Daily SMA 20",
        int(sma_above_count)
    )

    s2.metric(
        "Below Daily SMA 20",
        int(sma_below_count)
    )

    s3.metric(
        "SMA Unavailable",
        int(sma_unavailable_count)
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

    # -----------------------------------------------------
    # SELECT DISPLAY COLUMNS
    # -----------------------------------------------------

    display_df = display_df.reindex(
        columns=DISPLAY_COLUMNS
    )

    # -----------------------------------------------------
    # SORT
    # -----------------------------------------------------

    display_df = display_df.sort_values(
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

            "signal_week_high": st.column_config.NumberColumn(
                "Signal Week High",
                format="%.2f"
            ),

            "signal_week_low": st.column_config.NumberColumn(
                "Signal Week Low",
                format="%.2f"
            ),

            "price_position": st.column_config.TextColumn(
                "Price Position",
                width="medium"
            ),

            "daily_sma_position": st.column_config.TextColumn(
                "Daily SMA Position",
                width="medium"
            ),

            "daily_sma_20": st.column_config.NumberColumn(
                "Daily SMA 20",
                format="%.2f"
            ),

            "weekly_sma_20": st.column_config.NumberColumn(
                "Weekly SMA 20",
                format="%.2f"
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

            "pct_price_change": st.column_config.NumberColumn(
                "Signal % Change",
                format="%.2f%%"
            ),

            "associated_index": st.column_config.TextColumn(
                "Associated Index"
            ),

        }

    )


# =========================================================
# PRICE CLASSIFICATION DISPLAY
#
# ABOVE WEEKLY HIGH
# BELOW WEEKLY LOW
# WITHIN WEEKLY RANGE
#     ABOVE DAILY SMA 20
#     BELOW DAILY SMA 20
# =========================================================

def _display_price_classifications(df):

    if df.empty:
        st.info("No signals available.")
        return

    # -----------------------------------------------------
    # ABOVE WEEKLY HIGH
    # -----------------------------------------------------

    above_df = df[
        df["price_position"] == POSITION_ABOVE
    ].copy()

    with st.expander(
        f"🟢 {POSITION_ABOVE} | {len(above_df):,}",
        expanded=False
    ):

        _display_signal_table(above_df)

    # -----------------------------------------------------
    # BELOW WEEKLY LOW
    # -----------------------------------------------------

    below_df = df[
        df["price_position"] == POSITION_BELOW
    ].copy()

    with st.expander(
        f"🔴 {POSITION_BELOW} | {len(below_df):,}",
        expanded=False
    ):

        _display_signal_table(below_df)

    # -----------------------------------------------------
    # WITHIN WEEKLY RANGE
    # -----------------------------------------------------

    within_df = df[
        df["price_position"] == POSITION_WITHIN
    ].copy()

    with st.expander(
        f"🔵 {POSITION_WITHIN} | {len(within_df):,}",
        expanded=True
    ):

        # =============================================
        # ABOVE DAILY SMA 20
        # =============================================

        above_sma_df = within_df[
            within_df["daily_sma_position"] == SMA_ABOVE
        ].copy()

        with st.expander(
            f"🟢 {SMA_ABOVE} | {len(above_sma_df):,}",
            expanded=False
        ):

            _display_signal_table(above_sma_df)

        # =============================================
        # BELOW DAILY SMA 20
        # =============================================

        below_sma_df = within_df[
            within_df["daily_sma_position"] == SMA_BELOW
        ].copy()

        with st.expander(
            f"🔴 {SMA_BELOW} | {len(below_sma_df):,}",
            expanded=False
        ):

            _display_signal_table(below_sma_df)

        # =============================================
        # SMA UNAVAILABLE
        # =============================================

        unavailable_sma_df = within_df[
            within_df["daily_sma_position"] == SMA_UNAVAILABLE
        ].copy()

        if not unavailable_sma_df.empty:

            with st.expander(
                f"⚪ {SMA_UNAVAILABLE} | "
                f"{len(unavailable_sma_df):,}",
                expanded=False
            ):

                _display_signal_table(
                    unavailable_sma_df
                )

    # -----------------------------------------------------
    # PRICE DATA UNAVAILABLE
    # -----------------------------------------------------

    unavailable_df = df[
        df["price_position"] == POSITION_UNAVAILABLE
    ].copy()

    with st.expander(
        f"⚪ {POSITION_UNAVAILABLE} | "
        f"{len(unavailable_df):,}",
        expanded=False
    ):

        _display_signal_table(unavailable_df)


# =========================================================
# HIERARCHICAL SIGNAL DISPLAY
#
# YEAR
#   -> ASSET TYPE
#       -> SCANNER TYPE
#           -> PRICE CLASSIFICATION
#               -> SIGNALS
# =========================================================

def _display_hierarchical_signals(df):

    if df.empty:

        st.info(
            "No signals match the selected criteria."
        )

        return

    # -----------------------------------------------------
    # YEAR LEVEL
    # -----------------------------------------------------

    years = sorted(
        df["signal_year"].dropna().unique(),
        reverse=True
    )

    for year in years:

        year_df = df[
            df["signal_year"] == year
        ].copy()

        with st.expander(
            f"📅 {year} | {len(year_df):,} Signals",
            expanded=True
        ):

            # =============================================
            # ASSET TYPE LEVEL
            # =============================================

            asset_types = sorted(
                year_df["asset_type"]
                .dropna()
                .unique()
            )

            for asset_type in asset_types:

                asset_df = year_df[
                    year_df["asset_type"] == asset_type
                ].copy()

                with st.expander(
                    f"📊 {asset_type} | "
                    f"{len(asset_df):,} Signals",
                    expanded=True
                ):

                    # =====================================
                    # SCANNER TYPE LEVEL
                    # =====================================

                    scanner_types = sorted(
                        asset_df["scanner_type"]
                        .dropna()
                        .unique()
                    )

                    for scanner_type in scanner_types:

                        scanner_df = asset_df[
                            asset_df["scanner_type"] == scanner_type
                        ].copy()

                        scanner_df = scanner_df.sort_values(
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

                        with st.expander(
                            f"🔎 {scanner_type} | "
                            f"{len(scanner_df):,} Signals",
                            expanded=False
                        ):

                            # ---------------------------------
                            # POSITION SUMMARY
                            # ---------------------------------

                            _display_position_summary(
                                scanner_df
                            )

                            st.divider()

                            # ---------------------------------
                            # PRICE CLASSIFICATION
                            # ---------------------------------

                            _display_price_classifications(
                                scanner_df
                            )

    # -----------------------------------------------------
    # SIGNALS WITHOUT A VALID SIGNAL YEAR
    # -----------------------------------------------------

    unknown_year_df = df[
        df["signal_year"].isna()
    ].copy()

    if not unknown_year_df.empty:

        with st.expander(
            f"📅 Unknown Year | "
            f"{len(unknown_year_df):,} Signals",
            expanded=False
        ):

            _display_price_classifications(
                unknown_year_df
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
    # REFRESH BUTTON
    # -----------------------------------------------------

    col1, col2 = st.columns([1, 5])

    with col1:

        if st.button(
            "🔄 Refresh Signals",
            type="primary",
            key="refresh_scanner_signals"
        ):

            _load_scanner_signals.clear()

            st.rerun()

    # -----------------------------------------------------
    # LOAD DATA
    # -----------------------------------------------------

    try:

        with st.spinner("Loading scanner signals..."):

            df = _load_scanner_signals()

        if df.empty:

            st.info("No scanner signals found.")

            return

        # -------------------------------------------------
        # PREPARE DATA
        # -------------------------------------------------

        df = _prepare_signal_data(df)

        # -------------------------------------------------
        # SELECTION CRITERIA
        # -------------------------------------------------

        st.divider()

        st.markdown("### Selection Criteria")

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

            selected_asset = st.selectbox(
                "Asset Type",
                _filter_options(
                    df,
                    "asset_type"
                ),
                key="signal_asset_filter"
            )

        with c3:

            selected_scanner = st.selectbox(
                "Scanner Type",
                _filter_options(
                    df,
                    "scanner_type"
                ),
                key="signal_scanner_filter"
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
            "asset_type",
            selected_asset
        )

        filtered_df = _apply_filter(
            filtered_df,
            "scanner_type",
            selected_scanner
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
        # SIGNAL OVERVIEW
        # -------------------------------------------------

        st.divider()

        st.markdown("### Signal Overview")

        _display_summary(filtered_df)

        st.caption(
            f"Showing {len(filtered_df):,} signals "
            f"out of {len(df):,} total signals"
        )

        # -------------------------------------------------
        # HIERARCHICAL SIGNAL CLASSIFICATION
        # -------------------------------------------------

        st.divider()

        st.markdown("### Signal Classification")

        _display_hierarchical_signals(
            filtered_df
        )

    except Exception as e:

        st.error(
            f"Unable to load scanner signals: {e}"
        )

        from config.logger import log

        log(
            f"Scanner Signals Display Error: {e}"
        )
