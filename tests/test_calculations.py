"""Market calculations, checked against independent formulas."""

from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from operations.common.price_chart import RANGES
from operations.common.scan_workstation import last_day_of_signal
from operations.ops_nse.index_view import add_distances, srt_tone
from operations.ops_nse.yearly_view import annual_returns
from services.indicator.indicator_engine import calculate_indicators
from services.indicator.rs_engine import LOOKBACK, calculate_all_symbols
from services.market.session_service import IST, get_market_session
from services.nse.nse_data_service import _daily_frame, _parse_history_payload, calculate_srt
from services.nse.nse_vix_service import calculate_vix_features
from services.signals.signal_metrics import add_signal_metrics


def test_indicators_match_plain_formulas(daily_bars):
    bars = daily_bars(260)
    out = calculate_indicators(bars)
    assert out["sma_20"].iloc[-1] == pytest.approx(bars["close"].tail(20).mean(), abs=0.006)
    width = 2 * bars["close"].tail(20).std(ddof=0)
    assert out["bb_upper"].iloc[-1] - out["bb_middle"].iloc[-1] == pytest.approx(width, abs=0.011)
    assert out["sma_200"].iloc[198] == 0  # warm-up bars are stored as 0
    assert out["rsi_9"].between(0, 100).all()


def test_indicators_do_not_look_ahead(daily_bars):
    bars = daily_bars(300)
    full, partial = calculate_indicators(bars), calculate_indicators(bars.head(250))
    pd.testing.assert_frame_equal(full.head(250), partial)


def test_relative_strength_formula_and_history_requirement(daily_bars):
    stock, index = daily_bars(300, 1), daily_bars(300, 2)
    stocks = pd.concat([
        stock[["date"]].assign(symbol_id=1, stock_close=stock["close"]),
        stock[["date"]].tail(100).assign(symbol_id=2, stock_close=10.0),
    ])
    out = calculate_all_symbols(stocks, index[["date"]].assign(index_close=index["close"]))
    assert set(out["symbol_id"]) == {1}  # symbol 2 has too little history
    s, i = stock["close"], index["close"]
    expected = (s.iloc[-1] / s.iloc[-1 - LOOKBACK]) / (i.iloc[-1] / i.iloc[-1 - LOOKBACK]) - 1
    assert out["rs"].iloc[-1] == pytest.approx(expected)


def test_srt_is_per_symbol():
    dates = pd.date_range("2026-01-01", periods=124)
    prices = pd.concat([
        pd.DataFrame({"symbol_id": 1, "date": dates, "close": 10.0}),
        pd.DataFrame({"symbol_id": 2, "date": dates, "close": np.arange(1.0, 125.0)}),
    ])
    out = calculate_srt(prices)
    assert out.set_index("index_id")["srt"].to_dict() == {1: 1.0, 2: round(124 / 62.5, 2)}


def test_vix_regimes_follow_percentile():
    vix = pd.DataFrame({"date": pd.date_range("2026-01-01", periods=10), "vix": range(10, 20)})
    out = calculate_vix_features(vix)
    assert out["vix_regime"].tolist() == ["LOW"] + ["NORMAL"] * 4 + ["HIGH"] * 2 + ["EXTREME"] * 3
    assert out["vix_signal"].iloc[-1] == "HEDGE"


def test_annual_return_ignores_missing_months():
    monthly = pd.DataFrame({"Jan": [10.0, np.nan], "Feb": [np.nan, np.nan]}, index=[2025, 2026])
    result = annual_returns(monthly)
    assert result[2025] == pytest.approx(10.0)
    assert np.isnan(result[2026])


def test_index_distances_handle_missing_reference():
    frame = pd.DataFrame({
        "Close": [90, 50], "ATH": [100, 0], "52W High": [90, 100],
        "SRT": [1.0, 1.0], "Min SRT": [0.5, 1.0], "Max SRT": [1.5, 1.0],
    })
    out = add_distances(frame)
    assert out["% from ATH"].iloc[0] == -10
    assert np.isnan(out["% from ATH"].iloc[1])
    assert out["SRT range"].iloc[0] == 50


@pytest.mark.parametrize(("moment", "holiday", "state"), [
    ("2026-12-23 09:15", False, "open"),
    ("2026-12-23 09:05", False, "pre"),
    ("2026-12-23 15:31", False, "closed"),
    ("2026-12-23 11:00", True, "closed"),
    ("2026-12-26 11:00", False, "closed"),  # Saturday
])
def test_market_session(moment, holiday, state):
    now = datetime.fromisoformat(moment).replace(tzinfo=IST)
    holidays = {now.date()} if holiday else set()
    assert get_market_session(holidays, now).state == state


def test_history_payload_variants():
    assert _parse_history_payload([{"a": 1}]) == [{"a": 1}]
    assert _parse_history_payload({"d": '[{"a": 1}]'}) == [{"a": 1}]
    assert _parse_history_payload({"d": '{"a": 1} {"a": 2}'}) == [{"a": 1}, {"a": 2}]
    assert _parse_history_payload({"d": ""}) == []
    with pytest.raises(ValueError, match="Unexpected NSE response"):
        _parse_history_payload({"d": 5})


def test_daily_snapshot_parsing():
    csv = (
        "Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,"
        "Closing Index Value,Change(%),Volume\n"
        "Nifty 50,23-12-2026,100,110,90,105.456,-,1000\nUnknown,23-12-2026,1,1,1,1,1,1\n"
    )
    frame, skipped = _daily_frame(csv, {"NIFTY 50": 7})
    row = frame.iloc[0]
    assert (row["symbol_id"], row["close"], row["adj_close"]) == (7, 105.46, 105.46)
    assert row["pct_price_change"] == 0  # "-" is not a number
    assert skipped == {"UNKNOWN"}


def test_one_year_range_matches_each_timeframe():
    assert dict(RANGES["1d"])["1Y"] == 252
    assert dict(RANGES["1wk"])["1Y"] == 52
    assert dict(RANGES["1mo"])["1Y"] == 12


def test_weekly_signal_is_marked_at_the_end_of_its_week():
    monday = pd.Timestamp("2026-12-14")
    assert last_day_of_signal(monday, "1wk") == pd.Timestamp("2026-12-20")
    assert last_day_of_signal(monday, "1d") == monday
    assert last_day_of_signal(pd.Timestamp("2026-12-01"), "1mo") == pd.Timestamp("2026-12-31")


def test_srt_tone_follows_the_bands():
    assert [srt_tone(v) for v in (0.89, 0.9, 1.19, 1.2, float("nan"))] == [
        "up", "warn", "warn", "down", "",
    ]


def test_signal_metrics_place_the_close_against_the_signal_range():
    signals = pd.DataFrame({
        "scanner_bias": ["Buy", "Buy", "Sell", "Sell", "Buy"],
        "signal_high": [100.0] * 5,
        "signal_low": [80.0] * 5,
        "signal_close": [90.0] * 5,
        "daily_close": [111.0, 90.0, 75.0, 105.0, None],
        "daily_sma_20": [100.0, 95.0, 0.0, 100.0, 1.0],
        "daily_sma_50": [120.0, 90.0, 80.0, None, 1.0],
    })
    out = add_signal_metrics(signals)
    assert out["range_status"].tolist() == ["Above", "Within", "Below", "Above", "No data"]
    assert out["zone"].tolist() == [
        "10%+ above", "Within range", "5–10% below", "5–10% above", "No data"]
    assert out["outcome"].tolist() == [
        "With signal", "In range", "With signal", "Against signal", "No data"]
    assert out["distance_pct"].round(2).tolist()[:4] == [11.0, 0.0, -6.25, 5.0]
    assert out[["high_5", "high_10", "low_5", "low_10"]].iloc[0].round(2).tolist() == [
        105.0, 110.0, 76.0, 72.0]
    assert out["sma20_side"].tolist() == ["Above", "Below", "No data", "Above", "No data"]
    assert out["sma50_side"].tolist() == ["Below", "Above", "Below", "No data", "No data"]
