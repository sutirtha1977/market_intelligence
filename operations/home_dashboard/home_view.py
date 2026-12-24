# operations/home_dashboard/home_view.py

import logging

import streamlit as st

log = logging.getLogger(__name__)


def _safe(label, fn, *args):
    """Run a section; if it fails, show a small notice instead of a traceback."""
    try:
        fn(*args)
    except Exception:
        log.exception("Home section failed: %s", label)
        st.info(f"{label} is temporarily unavailable.")


def handle_home_operations():
    from core.widgets import style_home
    from operations.home_dashboard.home_ops.market_ops import handle_header_section
    from operations.home_dashboard.home_ops.srt_ops import handle_srt_section
    from operations.home_dashboard.home_ops.news_ops import handle_news_section

    # All home styling is shared in core/widgets.py (colors from core/styles.py).
    style_home()

    # Row 1: hero banner + KPI cards, full width (refreshes every minute)
    _safe("Market summary", handle_header_section, None)

    st.space("medium")

    st.subheader("Market intelligence")
    st.caption("Index breadth and the latest market headlines.")

    main_col, side_col = st.columns([2.15, 1], gap="medium")
    with main_col:
        _safe("Index SRT", handle_srt_section)

    with side_col:
        _safe("Market news", handle_news_section)