"""Global market figures and price precision."""

import pandas as pd
import pytest

from config.db_config import FOREX, stored_decimals
from core import tokens
from core.components import display_decimals, format_price
from operations.common import price_chart
from operations.ops_global import market_view
from services.equity.yahoo import yahoo_service
from services.indicator.indicator_engine import calculate_indicators, refresh_indicators
from services.market import global_market_service as service


def _yahoo_frame(symbol: str, closes: list[float]) -> pd.DataFrame:
    columns = pd.MultiIndex.from_product([[symbol], ["Open", "High", "Low", "Close", "Adj Close", "Volume"]])
    index = pd.DatetimeIndex(pd.date_range("2026-12-01", periods=len(closes)), name="Date")
    return pd.DataFrame([[c, c, c, c, c, 0] for c in closes], index=index, columns=columns)


@pytest.mark.parametrize(
    ("asset", "symbol", "expected"),
    [("yahoo_forex", "EURUSD=X", 1.08432), ("yahoo_usa_equity", "CAT", 1.08)],
)
def test_download_precision_depends_on_the_market(monkeypatch, asset, symbol, expected):
    monkeypatch.setattr(yahoo_service.yf, "download", lambda **_: _yahoo_frame(symbol, [1.08432, 1.09]))
    frame = yahoo_service._download_symbols_data([symbol], asset, "1d", "2026-12-01")[symbol]
    assert frame["Close"].iloc[0] == expected


def test_indicators_keep_fine_prices(daily_bars):
    bars = daily_bars(60, start=0.15)
    bars[["open", "high", "low", "close"]] = 0.1523
    assert calculate_indicators(bars, stored_decimals(FOREX))["sma_20"].iloc[-1] == 0.1523
    assert calculate_indicators(bars)["sma_20"].iloc[-1] == 0.15


def test_display_precision():
    assert display_decimals([2450.5, 2460.25]) == 2
    assert format_price(1.08432) == "1.0843"
    assert format_price(0.152345) == "0.152345"
    assert format_price(2650.39990234) == "2,650.40"
    assert format_price(float("nan")) == "—"


def test_chart_without_volume_studies(daily_bars):
    spec = price_chart.ChartSpec(title="X", timeframe="1d", overlays=("Volume",), volume_studies=False)
    bars = daily_bars(40)
    for column in price_chart.indicator_columns(spec.overlays, False):
        bars[column] = 1.0
    payload = price_chart.build_payload(bars, spec, tokens.LIGHT, tokens.SERIES_LIGHT)
    assert not payload["volume"]
    assert not any(line["key"] == "obv" for pane in payload["panes"] for line in pane["lines"])


def test_chart_line_colors(daily_bars):
    overlays = market_view.CHART_OVERLAYS
    spec = price_chart.ChartSpec(
        title="X", timeframe="1d", overlays=overlays, line_colors=market_view.CHART_COLORS
    )
    bars = daily_bars(40)
    for column in price_chart.indicator_columns(overlays, False):
        bars[column] = 1.0
    payload = price_chart.build_payload(bars, spec, tokens.LIGHT, tokens.SERIES_LIGHT)
    colors = {line["key"]: line["color"] for line in payload["panes"][0]["lines"]}
    blue = tokens.SERIES_LIGHT[0]
    assert colors == {
        "sma_50": tokens.LIGHT["up"],
        "sma_200": tokens.LIGHT["down"],
        "bb_upper": blue,
        "bb_lower": blue,
        "bb_middle": tokens.LIGHT["text"],
    }


@pytest.mark.parametrize(
    ("asset", "symbol", "exchange", "group"),
    [
        ("yahoo_global_index", "^DJI", "USA", "USA"),
        ("yahoo_commodity", "GC=F", "COMMODITY", "Metals"),
        ("yahoo_forex", "EURINR=X", "FOREX", "INR pairs"),
        ("yahoo_forex", "EURUSD=X", "FOREX", "Majors"),
        ("yahoo_crypto", "BTC-USD", "CRYPTO", ""),
    ],
)
def test_groups(asset, symbol, exchange, group):
    assert service.group_of(asset, symbol, exchange) == group


def _add_closes(db, symbol: str, closes: dict[str, float]) -> None:
    [(symbol_id,)] = db(
        "INSERT INTO yahoo_crypto_symbols (symbol, name, exchange) VALUES (%s, %s, 'CRYPTO') "
        "RETURNING symbol_id",
        (symbol, symbol),
    )
    for day, close in closes.items():
        db(
            "INSERT INTO yahoo_crypto_price (symbol_id, timeframe, date, open, high, low, close) "
            "VALUES (%s, '1d', %s, %s, %s, %s, %s)",
            (symbol_id, day, close, close, close, close),
        )


def test_changes_use_calendar_periods(db):
    _add_closes(db, "BTC-USD", {
        "2025-12-31": 50, "2026-11-24": 80, "2026-12-17": 90, "2026-12-23": 125, "2026-12-24": 100,
    })
    _add_closes(db, "NEW-USD", {"2026-12-24": 5})
    _add_closes(db, "OLD-USD", {"2026-01-05": 1, "2026-01-06": 2})

    frame = service.get_market_table("yahoo_crypto").set_index("symbol")
    btc = frame.loc["BTC-USD"]
    assert btc["chg_1d"] == pytest.approx(-20)
    assert btc["chg_1w"] == pytest.approx(100 / 90 * 100 - 100)
    assert btc["chg_1m"] == pytest.approx(25)
    assert btc["chg_ytd"] == pytest.approx(100)
    assert btc["from_high"] == pytest.approx(-20)
    assert frame.loc["NEW-USD", list(service.PERIODS)].isna().all()

    gainers, losers = service.movers(frame.reset_index(), "chg_1d")
    assert gainers.empty  # OLD-USD rose, but its prices are stale
    assert losers["symbol"].tolist() == ["BTC-USD"]


def test_every_view_renders_with_data(db, add_symbol):
    from streamlit.testing.v1 import AppTest

    for prefix, symbol, exchange in (
        ("yahoo_global_index", "^GSPC", "USA"),
        ("yahoo_commodity", "GC=F", "COMMODITY"),
        ("yahoo_forex", "USDINR=X", "FOREX"),
        ("yahoo_crypto", "BTC-USD", "CRYPTO"),
    ):
        add_symbol(prefix, symbol, exchange=exchange)
    refresh_indicators(list(service.MARKETS.values()))

    def page_script():
        import streamlit as st

        from operations.ops_global.global_ops import handle_global_market_operations

        st.cache_data.clear()
        handle_global_market_operations()

    page = AppTest.from_function(page_script, default_timeout=30).run()
    for view in ("Overview", *service.MARKETS):
        page.button_group(key="global_view").set_value(view).run()
        assert not page.exception, page.exception
        assert not page.error, [error.value for error in page.error]
        # the ranked list, and the table of all columns
        assert view == "Overview" or len(page.dataframe) == 2


def test_nse_views_render_with_data(db, add_symbol):
    from streamlit.testing.v1 import AppTest

    add_symbol("nse_india_index", "Nifty 50", exchange="Derivative Index")
    add_symbol("nse_india_index", "Nifty Auto", exchange="Sectoral Index", seed=2)
    add_symbol("nse_india_index", "India VIX", exchange="Derivative Index", seed=3)

    def page_script():
        import streamlit as st

        from operations.ops_nse.nse_ops import handle_index_overview_operations

        st.cache_data.clear()
        handle_index_overview_operations()

    page = AppTest.from_function(page_script, default_timeout=30).run()
    assert page.button_group(key="nse_view").value == "Overview"
    names = [name for table in page.dataframe for name in table.value["name"]]
    assert "India VIX" not in names
    for view in ("NSE Data", "SRT", "Overview"):
        page.button_group(key="nse_view").set_value(view).run()
        assert not page.exception, page.exception
        assert not page.error, [error.value for error in page.error]
