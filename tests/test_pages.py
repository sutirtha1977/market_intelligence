"""Every page renders without an exception, with and without data."""

import pytest
from streamlit.testing.v1 import AppTest

from app import PAGES

ENTRIES = [entry.key for entries in PAGES.values() for entry in entries]


def _render(key):
    import streamlit as st

    from app import PAGES

    st.set_page_config(layout="wide")
    next(e for entries in PAGES.values() for e in entries if e.key == key).render()


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    import streamlit as st

    from operations.market_today import news_ops
    from services.market import nse_status_service

    def unavailable(*_, **__):
        raise ConnectionError("offline")

    monkeypatch.setattr(news_ops, "fetch_news", unavailable)
    monkeypatch.setattr(nse_status_service, "_client", unavailable)
    st.cache_data.clear()


def _open(key) -> AppTest:
    page = AppTest.from_function(_render, args=(key,), default_timeout=30).run()
    assert not page.exception, page.exception
    assert not page.error, [error.value for error in page.error]
    return page


@pytest.mark.parametrize("key", ENTRIES)
def test_page_renders_on_an_empty_database(db, key):
    _open(key)


@pytest.mark.parametrize("key", ENTRIES)
def test_page_renders_with_data(db, add_symbol, key):
    from services.indicator.indicator_engine import refresh_indicators
    from services.nse.nse_data_service import update_nse_index_srt

    add_symbol("nse_india_index", "Nifty 50", exchange="Derivative Index")
    add_symbol("yahoo_india_equity", "AAA")
    refresh_indicators(["nse_india_index", "yahoo_india_equity"])
    update_nse_index_srt()
    _open(key)


def test_destructive_actions_need_confirmation(db):
    page = AppTest.from_function(_render, args=("admin_operations",), default_timeout=30).run()
    page.button_group(key="admin_workspace").set_value("Database").run()
    assert page.button(key="run_refresh_symbols").disabled
    page.checkbox(key="confirm_refresh_symbols").check().run()
    assert not page.button(key="run_refresh_symbols").disabled
