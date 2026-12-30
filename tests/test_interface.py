"""Design tokens, HTML escaping and chart payloads."""

import json
import re
import tomllib
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from config import settings
from config.db_config import asset_tables
from core import tokens
from core.components import Tick, tape_html
from core.tokens import active_palette
from operations.common import compare_chart, market_summary, price_chart, tape
from operations.ops_charts.chart_ops import (
    period_return,
    trend_reading,
    versus_average,
)
from operations.ops_global import market_view
from operations.ops_nse import index_view
from operations.ops_symbols.profile_format import format_field, profile_sections
from services.common import news_service
from services.common.holiday_service import read_holiday_file

ROOT = Path(__file__).parent.parent


def test_streamlit_theme_mirrors_tokens():
    theme = tomllib.loads((ROOT / ".streamlit/config.toml").read_text())["theme"]
    for name, palette in (("light", tokens.LIGHT), ("dark", tokens.DARK)):
        section = theme[name]
        pairs = {
            "primaryColor": "accent", "backgroundColor": "bg", "textColor": "text",
            "secondaryBackgroundColor": "surface", "borderColor": "border",
            "greenColor": "up", "redColor": "down",
        }
        for option, token in pairs.items():
            assert section[option] == palette[token], (name, option)
    assert tuple(theme["chartCategoricalColors"]) == tokens.SERIES_LIGHT
    assert tuple(theme["dark"]["chartCategoricalColors"]) == tokens.SERIES_DARK


def test_stylesheet_uses_only_defined_variables():
    css = (ROOT / "core/theme.css").read_text()
    used = set(re.findall(r"var\(--mi-([a-z0-9-]+)\)", css))
    assert used <= {*tokens.LIGHT, "section"}
    assert tokens.LIGHT.keys() == tokens.DARK.keys()


def _luminance(color: str) -> float:
    channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return sum(w * c for w, c in zip((0.2126, 0.7152, 0.0722), linear, strict=True))


@pytest.mark.parametrize("palette", [tokens.LIGHT, tokens.DARK])
@pytest.mark.parametrize("ink", ["text", "text-2", "muted", "accent", "up", "down", "warn"])
@pytest.mark.parametrize("ground", ["surface", "bg"])
def test_text_contrast_meets_wcag_aa(palette, ink, ground):
    light, dark = sorted((_luminance(palette[ink]), _luminance(palette[ground])), reverse=True)
    assert (light + 0.05) / (dark + 0.05) >= 4.5


@pytest.mark.parametrize("palette", [tokens.LIGHT, tokens.DARK])
@pytest.mark.parametrize("ink", ["band-ink", "band-muted", "band-up", "band-down"])
@pytest.mark.parametrize("ground", ["band-from", "band-to"])
def test_header_band_text_meets_wcag_aa(palette, ink, ground):
    light, dark = sorted((_luminance(palette[ink]), _luminance(palette[ground])), reverse=True)
    assert (light + 0.05) / (dark + 0.05) >= 4.5


def _spec(**options):
    return price_chart.ChartSpec(title="</script><b>X", timeframe="1d", **options)


def _history(daily_bars, spec):
    bars = daily_bars(40)
    for column in price_chart.indicator_columns(spec.overlays, spec.relative_strength):
        bars[column] = 1.0
    return bars


def test_chart_payload_cannot_break_out_of_the_script(daily_bars):
    spec = _spec(overlays=("SMA 20", price_chart.BOLLINGER))
    payload = price_chart.build_payload(
        _history(daily_bars, spec), spec, tokens.LIGHT, tokens.SERIES_LIGHT
    )
    page = price_chart.render_page(payload)
    assert "</script><b>X" not in page
    assert 'integrity="sha384-' in page
    embedded = re.search(r"const D = (.*?), T = D\.theme", page).group(1)
    assert json.loads(embedded)["title"] == "</script><b>X"


def test_signal_marks_the_bar_on_or_before_its_date(daily_bars):
    bars = daily_bars(40)
    saturday = bars["date"].iloc[-5] + (bars["date"].iloc[-4] - bars["date"].iloc[-5]) / 2
    spec = _spec(signal=price_chart.SignalMark(saturday, 2.0, 1.0, short=True))
    payload = price_chart.build_payload(
        _history(daily_bars, spec), spec, tokens.LIGHT, tokens.SERIES_LIGHT
    )
    assert payload["marker"] == {"time": f"{bars['date'].iloc[-5]:%Y-%m-%d}", "short": True}


def test_chart_studies_can_be_hidden(daily_bars):
    spec = _spec(relative_strength=True, rsi=False, obv=False, overlays=(price_chart.VOLUME,))
    payload = price_chart.build_payload(
        _history(daily_bars, spec), spec, tokens.LIGHT, tokens.SERIES_LIGHT
    )
    assert [line["key"] for pane in payload["panes"] for line in pane["lines"]] == ["rs", "rs_ma"]
    assert payload["volume"]  # volume bars stay when the OBV pane is hidden


def test_chart_extra_lines_join_their_panel(daily_bars):
    spec = _spec(
        overlays=(price_chart.VOLUME,), extra_lines=("RSI 14", "OBV SMA 21", "Volume SMA 20"),
        zoom_controls=True,
    )
    bars = _history(daily_bars, spec)
    bars[["rsi_14", "obv_sma_21", "sma_20_vol"]] = 1.0
    payload = price_chart.build_payload(bars, spec, tokens.LIGHT, tokens.SERIES_LIGHT)
    keys = [[line["key"] for line in pane["lines"]] for pane in payload["panes"]]
    assert "rsi_14" in keys[1] and "obv_sma_21" in keys[2]
    assert [line["key"] for line in payload["volumeLines"]] == ["sma_20_vol"]
    assert payload["zoomControls"]


def test_period_return_needs_enough_history(daily_bars):
    bars = daily_bars(40)
    month_ago = bars.loc[bars["date"] <= bars["date"].iat[-1] - pd.DateOffset(months=1), "close"]
    expected = (bars["close"].iat[-1] / month_ago.iat[-1] - 1) * 100
    assert period_return(bars, pd.DateOffset(months=1)) == pytest.approx(expected)
    assert period_return(bars, pd.DateOffset(years=1)) is None


def test_versus_average_excludes_the_latest_bar():
    assert versus_average(pd.Series([100.0] * 20 + [250.0])) == 2.5
    assert versus_average(pd.Series([250.0])) is None


def test_trend_reading_names_the_averages_on_each_side():
    last = pd.Series({"close": 100.0, "sma_20": 90.0, "sma_50": 110.0, "sma_100": float("nan")})
    assert trend_reading(last) == "Above SMA 20; below SMA 50"
    assert trend_reading(pd.Series({"close": 100.0})) == ""


def test_market_tiles_rank_and_escape():
    frame = pd.DataFrame({
        "symbol": ["A", "B", "C"], "name": ["Alpha", "<b>Beta</b>", None],
        "close": [10.0, 20.0, 30.0], "chg_1d": [-1.0, 2.0, float("nan")],
        "date": pd.to_datetime(["2026-12-24"] * 3),
    })
    rows = market_summary.ranked(frame, "chg_1d")
    assert rows["symbol"].tolist() == ["B", "A"]
    assert market_summary.lead_sentence(rows, "chg_1d") == "<b>Beta</b> led; Alpha lagged on the day"
    html = market_summary.tiles_html(rows, "chg_1d")
    assert "<b>Beta</b>" not in html and "&lt;b&gt;Beta" in html


def test_market_summary_and_side_panel():
    frame = pd.DataFrame({
        "symbol": ["A", "B"], "name": ["<i>Alpha</i>", "Beta"], "close": [110.0, 90.0],
        "chg_1d": [1.0, -1.0], "chg_1w": [None, 2.0], "chg_1m": [1.0, 1.0], "chg_ytd": [1.0, 1.0],
        "from_high": [-1.0, -9.0], "rsi_14": [75.0, None], "sma_50": [100.0, 100.0],
        "sma_200": [None, 100.0], "date": pd.to_datetime(["2026-12-24"] * 2),
    })
    values = [stat.value for stat in market_view.summary_stats(frame, "chg_1d")]
    assert values == ["1 of 2", "1 of 2", "0 of 1", "1", "1"]
    html = market_view.header_html(frame.iloc[0])
    assert "&lt;i&gt;Alpha" in html and "+1.00%" in html
    facts = {stat.label: stat.value for stat in market_view.fact_stats(frame.iloc[0])}
    assert facts["1 week"] == "—" and facts["50 and 200 day"] == "Above 50"


def test_srt_comparison_lines_up_dates_and_marks_the_levels():
    dates = pd.to_datetime(["2026-12-22", "2026-12-23", "2026-12-24"])
    srt = pd.DataFrame({"date": dates, "srt": [1.0, 1.1, 1.2]})
    prices = pd.DataFrame({"date": dates[1:], "close": [100.0, 101.0], "open": [99.0, 100.0]})
    data = index_view.comparison_data(srt, prices)
    assert data.columns.tolist() == ["date", "srt", "close"] and len(data) == 2

    payload = compare_chart.build_payload(data, "Nifty Auto", 0.74, 1.42, active_palette())
    assert [row["time"] for row in payload["rows"]] == ["2026-12-23", "2026-12-24"]
    assert [(line["title"], line["value"]) for line in payload["levels"]] == [
        ("Historical high", 1.42), ("Historical low", 0.74)]
    assert "__DATA__" not in compare_chart.render_page(payload)


def test_profile_formatting():
    assert format_field("marketCap", 1_234_000_000) == "1.23 B"
    assert format_field("returnOnEquity", 0.1234) == "12.34%"
    assert format_field("beta", float("nan")) == "—"
    sections = dict(profile_sections({"sector": "Energy", "sectorDisp": "", "beta": None}))
    assert sections == {"Identity": [("Sector", "sector", "Energy")]}


def test_news_drops_unsafe_links(monkeypatch):
    feed = b"""<rss version="2.0"><channel>
      <item><title>Older</title><link>https://a.test/1</link>
        <pubDate>Wed, 23 Dec 2026 10:00:00 +0530</pubDate></item>
      <item><title>Newer</title><link>javascript:alert(1)</link>
        <pubDate>Thu, 24 Dec 2026 10:00:00 +0530</pubDate></item></channel></rss>"""

    class Response:
        content = feed

        def raise_for_status(self):
            pass

    monkeypatch.setattr(news_service.requests, "get", lambda *_, **__: Response())
    news = news_service.fetch_news()
    assert news["title"].tolist() == ["Newer", "Older"]
    assert news["link"].tolist() == ["", "https://a.test/1"]


def test_env_file_parsing(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# comment\nMI_DB_USER = someone\nMI_DB_PASSWORD='a=b#c'\n\nbroken\n")
    assert settings._read_env_file(env) == {"MI_DB_USER": "someone", "MI_DB_PASSWORD": "a=b#c"}


def test_no_credentials_in_source():
    pattern = re.compile(r"postgresql(\+\w+)?://\w+:[^@\s{]+@|[\"']password[\"']\s*:\s*[\"'][^\"']+[\"']")
    offenders = [
        str(path.relative_to(ROOT)) for path in ROOT.rglob("*.py")
        if not {".venv", "tests"} & set(path.parts) and pattern.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_unknown_asset_key_is_rejected():
    with pytest.raises(ValueError, match="Unknown asset type"):
        asset_tables("yahoo; DROP TABLE x")


def test_holiday_file_is_valid():
    holidays = read_holiday_file()
    assert holidays["holiday_date"].is_unique
    assert holidays["holiday_date"].dt.year.max() >= 2026


def test_header_tape_escapes_and_tones():
    html = tape_html([Tick("<b>A</b>", "1", 1.5), Tick("India VIX", "13", 2.0, toned=False)])
    assert "&lt;b&gt;A" in html and 'class="up">▲ +1.50%' in html
    assert 'class="">▲ +2.00%' in html  # a rising VIX is not coloured as good news
    assert tape_html([]) == ""


def test_tape_skips_instruments_without_a_price():
    day = date(2026, 12, 29)
    quote = {"label": "Nifty 50", "close": 25000.0, "pct": 0.5, "date": day}
    empty = {"label": "Nifty Bank", "close": None, "pct": None, "date": None}
    assert [t.label for t in tape.tape_ticks({"india": [quote, empty]})] == ["Nifty 50"]
    assert tape.tape_ticks({}) == []
