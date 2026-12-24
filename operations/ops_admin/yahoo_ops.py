# operations/ops_admin/yahoo_ops.py
import streamlit as st
from datetime import datetime

from config.logger import log, clear_log
from config.db_config import ASSET_CHOICE_MAP

from core.styles import resolve_css_style_tokens
from core.ui_helpers import action_button, show_message

from services.equity.yahoo.yahoo_service import insert_yahoo_price_data
from services.indicator.indicator_engine import refresh_indicators
# from services.symbol.symbol_service import refresh_yahoo_symbol_info


# --------------------------------------------------------------------------
st.session_state.setdefault("yahoo_message", None)

# A compact, intentionally scoped visual treatment for this operational page.
# The application-level theme supplies the light/dark palette; this adds the
# workflow-specific accents and hierarchy.
PAGE_STYLE = resolve_css_style_tokens("""
<style>
/* ---------- page hero ---------- */
.st-key-yahoo_hero {
    position: relative;
    overflow: hidden;
    padding: 1.35rem 1.5rem;
    margin-bottom: 1rem;
    font-family: ${font_family};
    background:
        radial-gradient(circle at 88% 8%, color-mix(in srgb, var(--mi-accent, ${blue_60}) 18%, transparent) 0, transparent 33%),
        linear-gradient(120deg, color-mix(in srgb, var(--mi-accent, ${blue_60}) 8%, var(--mi-surface, ${gray_0})) 0%, var(--mi-surface, ${gray_0}) 60%, color-mix(in srgb, ${violet_70} 8%, var(--mi-surface, ${gray_0})) 100%);
    border: 1px solid var(--mi-border, ${gray_15});
    border-radius: 18px;
    box-shadow: ${shadow_large_card};
}
.st-key-yahoo_hero::before {
    content: "";
    position: absolute;
    inset: 0 auto 0 0;
    width: 5px;
    background: linear-gradient(180deg, ${blue_60}, ${teal_50}, ${violet_70});
}
.yahoo-eyebrow {
    margin-bottom: .35rem;
    font-size: ${font_xsmall};
    font-weight: ${weight_bold};
    letter-spacing: .11em;
    text-transform: uppercase;
    color: var(--mi-accent-dark, ${blue_80});
}
.yahoo-hero-title {
    margin: 0;
    color: var(--mi-text, ${gray_90});
    font-size: ${font_display};
    font-weight: ${weight_extrabold};
    letter-spacing: -.025em;
    line-height: 1.15;
}
.yahoo-hero-copy {
    max-width: 46rem;
    margin-top: .45rem;
    color: var(--mi-text-secondary, ${neutral});
    font-size: ${font_body_small};
    line-height: 1.55;
}

/* ---------- workflow switcher ---------- */
.st-key-yahoo_workflow_switcher {
    display: inline-block;
    padding: .5rem .65rem .15rem;
    margin-bottom: .85rem;
    background: color-mix(in srgb, var(--mi-surface, ${gray_0}) 88%, var(--mi-accent-soft, ${blue_100}));
    border: 1px solid var(--mi-border, ${gray_15});
    border-radius: 14px;
}
.yahoo-switcher-label {
    margin-bottom: .35rem;
    color: var(--mi-text-secondary, ${neutral});
    font-size: ${font_xsmall};
    font-weight: ${weight_bold};
    letter-spacing: .08em;
    text-transform: uppercase;
}

/* ---------- operation cards ---------- */
.st-key-yahoo_price_card,
.st-key-yahoo_indicators_card,
.st-key-yahoo_rs_card {
    position: relative;
    overflow: hidden;
    padding: 1.2rem 1.25rem 1.25rem;
    font-family: ${font_family};
    background: linear-gradient(
        135deg,
        color-mix(in srgb, var(--card-accent) 7%, var(--mi-surface, ${gray_0})) 0%,
        var(--mi-surface, ${gray_0}) 58%,
        color-mix(in srgb, var(--card-accent) 3%, var(--mi-surface, ${gray_0})) 100%
    );
    border: 1px solid color-mix(in srgb, var(--card-accent) 22%, var(--mi-border, ${gray_15}));
    border-radius: 16px;
    box-shadow: ${shadow_card};
    transition: border-color .18s ease, box-shadow .18s ease, transform .18s ease;
}
.st-key-yahoo_price_card { --card-accent: ${blue_60}; }
.st-key-yahoo_indicators_card { --card-accent: ${teal_50}; }
.st-key-yahoo_rs_card { --card-accent: ${violet_70}; }
.st-key-yahoo_price_card:hover,
.st-key-yahoo_indicators_card:hover,
.st-key-yahoo_rs_card:hover {
    border-color: color-mix(in srgb, var(--card-accent) 42%, var(--mi-border, ${gray_15}));
    box-shadow: ${shadow_large_card_hover};
    transform: translateY(-2px);
}

/* ---------- card header ---------- */
.yahoo-card-head { display: flex; align-items: center; gap: 13px; margin-bottom: .95rem; }
.yahoo-card-icon {
    flex: 0 0 44px;
    width: 44px; height: 44px;
    display: flex; align-items: center; justify-content: center;
    border: 1px solid color-mix(in srgb, var(--card-accent) 28%, var(--mi-border, ${gray_15}));
    border-radius: 13px;
    color: var(--card-accent);
    background: color-mix(in srgb, var(--card-accent) 11%, var(--mi-surface, ${gray_0}));
    font-size: 1.25rem;
}
.yahoo-card-title { color: var(--mi-text, ${gray_90}); font-size: ${font_title}; font-weight: ${weight_extrabold}; line-height: 1.2; }
.yahoo-card-desc  { margin-top: 2px; color: var(--mi-text-secondary, ${neutral}); font-size: ${font_body_small}; line-height: 1.4; }
.yahoo-card-meta {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    margin-top: .2rem;
    color: var(--card-accent);
    font-size: ${font_xsmall};
    font-weight: ${weight_semibold};
}
.yahoo-card-note {
    margin: .85rem 0;
    color: var(--mi-text-secondary, ${neutral});
    font-size: ${font_compact};
    line-height: 1.45;
}

/* ---------- card actions ---------- */
.st-key-yahoo_price_card .stButton > button,
.st-key-yahoo_indicators_card .stButton > button,
.st-key-yahoo_rs_card .stButton > button {
    width: 100%;
    min-height: 2.9rem;
    border: none;
    border-radius: 11px;
    background: linear-gradient(
        135deg,
        var(--card-accent),
        color-mix(in srgb, var(--card-accent) 72%, ${black})
    );
    box-shadow: 0 7px 16px color-mix(in srgb, var(--card-accent) 28%, transparent);
    transition: filter .15s ease, transform .15s ease;
}
.st-key-yahoo_price_card .stButton > button,
.st-key-yahoo_indicators_card .stButton > button,
.st-key-yahoo_rs_card .stButton > button,
.st-key-yahoo_price_card .stButton > button p,
.st-key-yahoo_indicators_card .stButton > button p,
.st-key-yahoo_rs_card .stButton > button p {
    color: ${white};
    font-size: ${font_base};
    font-weight: ${weight_semibold};
}
.st-key-yahoo_price_card .stButton > button:hover,
.st-key-yahoo_indicators_card .stButton > button:hover,
.st-key-yahoo_rs_card .stButton > button:hover {
    filter: brightness(1.08);
    transform: translateY(-1px);
}

@media (prefers-reduced-motion: reduce) {
    .st-key-yahoo_price_card,
    .st-key-yahoo_indicators_card,
    .st-key-yahoo_rs_card,
    .st-key-yahoo_price_card .stButton > button,
    .st-key-yahoo_indicators_card .stButton > button,
    .st-key-yahoo_rs_card .stButton > button {
        transition: none;
    }
}
</style>
""")


# --------------------------------------------------------------------------
def get_asset_choice(key: str) -> tuple[str, str]:

    asset_label = st.selectbox(
        "Asset type",
        list(ASSET_CHOICE_MAP.keys()),
        key=key
    )

    return asset_label, ASSET_CHOICE_MAP[asset_label]


# --------------------------------------------------------------------------
def section_header(
    title: str,
    description: str,
    icon: str,
    meta: str,
) -> None:

    st.html(
        f"""
        <div class="yahoo-card-head">
            <div class="yahoo-card-icon"><i class="bi bi-{icon}"></i></div>
            <div>
                <div class="yahoo-card-title">{title}</div>
                <div class="yahoo-card-desc">{description}</div>
                <div class="yahoo-card-meta"><i class="bi bi-lightning-charge-fill"></i>{meta}</div>
            </div>
        </div>
        """,
    )


# --------------------------------------------------------------------------
def operation_price_data() -> None:

    with st.container(key="yahoo_price_card", border=True):

        section_header(
            "Price data",
            "Backfill or update Yahoo Finance price history for an asset universe.",
            icon="cloud-download",
            meta="Historical market data",
        )

        asset_col, symbols_col, date_col = st.columns(
            [1.15, 2.1, 1.2],
            vertical_alignment="bottom",
        )

        with asset_col:
            asset_label, asset_type = get_asset_choice("yahoo_price_asset")

        with symbols_col:
            symbols = st.text_input(
                "Symbols",
                value="ALL",
                key="yahoo_symbols",
                help="Enter symbols to update: ALL or comma-separated."
            ).strip()

        with date_col:
            start_date = st.date_input(
                "Start date",
                value=datetime(1999, 1, 1),
                min_value=datetime(1980, 1, 1),
                max_value=datetime.today(),
                key="yahoo_start_date"
            )

        st.html(
            "<div class='yahoo-card-note'>Use <strong>ALL</strong> to update the full universe, or enter a comma-separated list to run a focused refresh.</div>",
        )

        # Numerical progress only — no graphical progress bar
        progress_text = {}

        def update_progress(timeframe, completed, total):

            if timeframe not in progress_text:
                progress_text[timeframe] = st.empty()

            progress_text[timeframe].caption(
                f"**{timeframe}** — {completed:,} / {total:,} symbols processed"
            )

        def task():

            clear_log()

            try:
                log(f"Yahoo update: {asset_type} {symbols}")

                failed = insert_yahoo_price_data(
                    asset_type=asset_type,
                    symbols=symbols,
                    start_date=start_date.strftime("%Y-%m-%d"),
                    progress_callback=update_progress,
                )

                # if asset_type == "yahoo_india_equity":
                #     refresh_yahoo_symbol_info()

                if failed:
                    st.session_state.yahoo_message = (
                        f"FAILED: {', '.join(failed)}"
                    )
                else:
                    st.session_state.yahoo_message = (
                        f"{asset_label} Price Data update successful."
                    )

            except Exception as e:
                st.session_state.yahoo_message = f"ERROR: {e}"
                raise

        action_button(
            "Update price data",
            task,
            transparent_overlay=True
        )

# --------------------------------------------------------------------------
def operation_indicators() -> None:

    indicator_col, rs_col = st.columns(2, gap="large", vertical_alignment="top")

    # ==============================================================
    # TECHNICAL INDICATORS
    # ==============================================================

    with indicator_col:

        with st.container(key="yahoo_indicators_card", border=True, height="stretch"):

            section_header(
                "Technical indicators",
                "Recalculate technical indicators for the selected asset type.",
                icon="graph-up-arrow",
                meta="Derived analytics",
            )

            asset_label, asset_type = get_asset_choice(
                "yahoo_indicator_asset"
            )

            st.html(
                "<div class='yahoo-card-note'>Indicators are computed from the price history already stored for the selected universe.</div>",
            )

            # Numerical progress only
            progress_text = {}

            def update_indicator_progress(
                timeframe,
                completed,
                total
            ):

                if timeframe not in progress_text:
                    progress_text[timeframe] = st.empty()

                progress_text[timeframe].caption(
                    f"**{timeframe}** — "
                    f"{completed:,} / {total:,} symbols processed"
                )

            def indicator_task():

                try:

                    log(f"Refreshing indicators for {asset_type}")

                    refresh_indicators(
                        asset_types=[asset_type],
                        progress_callback=update_indicator_progress,
                    )

                    st.session_state.yahoo_message = (
                        f"{asset_label} Indicators update successful."
                    )

                except Exception as e:

                    st.session_state.yahoo_message = f"ERROR: {e}"
                    raise

            action_button(
                "Refresh indicators",
                indicator_task,
                transparent_overlay=True
            )

    # ==============================================================
    # RELATIVE STRENGTH
    # ==============================================================

    with rs_col:

        with st.container(key="yahoo_rs_card", border=True, height="stretch"):

            section_header(
                "Relative strength",
                "Calculate relative-strength data for the India equity universe.",
                icon="activity",
                meta="India equity only",
            )

            rs_asset_type = ASSET_CHOICE_MAP["INDIA Equity"]

            st.caption("**Universe**  ·  India Equity")
            st.html(
                "<div class='yahoo-card-note'>Relative strength compares each symbol with the configured market benchmark across its available timeframes.</div>",
            )

            # Numerical progress only
            rs_progress_text = {}

            def update_rs_progress(
                timeframe,
                phase,
                completed,
                total
            ):

                if timeframe not in rs_progress_text:
                    rs_progress_text[timeframe] = st.empty()

                rs_progress_text[timeframe].caption(
                    f"**{timeframe}** — {phase} — "
                    f"{completed:,} / {total:,} symbols processed"
                )

            def rs_task():

                try:

                    from services.indicator.rs_engine import (
                        run_rs_engine
                    )

                    log(f"Starting RS computation for {rs_asset_type}")

                    run_rs_engine(
                        asset_type=rs_asset_type,
                        progress_callback=update_rs_progress,
                    )

                    st.session_state.yahoo_message = (
                        "India Equity Relative Strength update successful."
                    )

                except Exception as e:

                    st.session_state.yahoo_message = f"ERROR: {e}"
                    raise

            action_button(
                "Update relative strength",
                rs_task,
                transparent_overlay=True
            )



# --------------------------------------------------------------------------
def handle_yahoo_operations():

    st.html(PAGE_STYLE)

    with st.container(key="yahoo_hero", border=True):
        hero_col, context_col = st.columns([4.8, 1.2], vertical_alignment="center")

        with hero_col:
            st.html(
                """
                <div class="yahoo-eyebrow">Admin workspace · Market data pipeline</div>
                <div class="yahoo-hero-title">Yahoo Finance operations</div>
                <div class="yahoo-hero-copy">Refresh source prices, rebuild derived indicators, and calculate relative strength from one focused operational console.</div>
                """
            )

        with context_col:
            st.badge(
                "Yahoo Finance",
                icon=":material/cloud_sync:",
                color="blue",
            )
            st.badge(
                "Operator console",
                icon=":material/tune:",
                color="violet",
            )

    with st.container(key="yahoo_workflow_switcher"):
        st.html("<div class='yahoo-switcher-label'>Choose a workflow</div>")
        choice = st.segmented_control(
            "Yahoo workflow",
            options=["Price data", "Indicators"],
            default="Price data",
            key="yahoo_workflow",
            label_visibility="collapsed",
        ) or "Price data"

    message_placeholder = st.empty()

    form_container = st.container()

    operations_map = {
        "Price data": operation_price_data,
        "Indicators": operation_indicators,
    }

    if choice in operations_map:
        with form_container:
            operations_map[choice]()

    with message_placeholder.container():
        show_message("yahoo_message")


# --------------------------------------------------------------------------
