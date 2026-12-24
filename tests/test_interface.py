"""Design tokens, HTML escaping and chart payloads."""

import json
import re
import tomllib
from datetime import date
from pathlib import Path

import pytest

from config import settings
from config.db_config import asset_tables
from core import tokens
from operations.common import price_chart
from operations.home_dashboard.home_ops.srt_ops import _tape_html, _tile_html, clean_rows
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


def test_breadth_rows_flag_stale_and_escape_names():
    rows = clean_rows([
        {"index_name": "<img>", "index_segment": None, "date": date(2026, 12, 24), "srt": 1.1},
        {"index_name": "Old", "index_segment": "Sectoral Index", "date": date(2026, 12, 1), "srt": 0.9},
        {"index_name": "No value", "index_segment": "", "date": date(2026, 12, 24), "srt": None},
    ])
    assert [row["stale"] for row in rows] == [False, True]
    assert "<img>" not in _tile_html(rows[0]) + _tape_html(rows[:1])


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
