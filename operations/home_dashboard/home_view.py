"""Home dashboard: key rates, index breadth and headlines."""

import streamlit as st

from operations.home_dashboard.home_ops.market_ops import render_key_rates
from operations.home_dashboard.home_ops.news_ops import render_news
from operations.home_dashboard.home_ops.srt_ops import render_breadth


def handle_home_operations() -> None:
    render_key_rates()
    breadth, news = st.columns([2.3, 1], gap="medium")
    with breadth, st.container(key="panel_breadth"):
        render_breadth()
    with news, st.container(key="panel_news"):
        render_news()
