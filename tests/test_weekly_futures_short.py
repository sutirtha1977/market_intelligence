"""Futures short conditions study."""

import pandas as pd
import pytest

from research.weekly_futures_short.study import (
    ABOVE,
    BREAK,
    CONDITIONS,
    MAIN,
    analyse,
    difference,
    flag_conditions,
)

PASSING = {
    "close": 90.0, "sma_20": 95.0, "sma_50": 96.0, "sma_200": 97.0,
    "rsi_9": 40.0, "wma_rsi_9_21": 48.0, "ema_rsi_9_3": 45.0,
}
BEFORE = PASSING | {"rsi_9": 52.0, "wma_rsi_9_21": 50.0}


def make_bars(now=None, before=None, after=(89, 80, 93, 95, 90)):
    """The week before, the signal week (range 88-92) and five later closes."""
    later = [PASSING | {"close": float(c)} for c in after]
    bars = pd.DataFrame([BEFORE | (before or {}), PASSING | (now or {}), *later])
    return bars.assign(
        symbol_id=1, symbol="AAA", volume=1000.0, open=bars["close"],
        high=bars["close"] + 2, low=bars["close"] - 2,
        date=pd.date_range("2020-01-06", periods=len(bars), freq="7D").astype("datetime64[ns]"),
    )


def test_all_conditions_give_one_signal_with_known_outcomes():
    result = analyse(make_bars())
    row = result["signals"].iloc[0]
    assert result["counts"]["Signals used"] == 1 and row["close"] == 90
    assert [row[f"class_{k}w"] for k in range(1, 6)] == ["Within", "Below", "Above", "Above", "Within"]
    assert row["previous_rsi_9"] == 52


@pytest.mark.parametrize(("now", "before", "failing"), [
    ({"sma_20": 90.0}, None, "Close < SMA 20"),
    ({"sma_50": 90.0}, None, "Close < SMA 50"),
    ({"sma_200": 90.0}, None, "Close < SMA 200"),
    ({"sma_200": 0.0}, None, "Close < SMA 200"),
    (None, {"rsi_9": 50.0}, "Previous RSI 9 > its WMA 21"),
    ({"rsi_9": 48.0, "ema_rsi_9_3": 49.0}, None, "RSI 9 < its WMA 21"),
    ({"ema_rsi_9_3": 40.0}, None, "RSI 9 < its EMA 3"),
    ({"wma_rsi_9_21": 50.0}, None, "WMA 21 of RSI 9 falling"),
])
def test_each_condition_is_required(now, before, failing):
    bars = make_bars(now, before)
    flags = flag_conditions(bars).iloc[1]
    assert [name for name in CONDITIONS if not flags[name]] == [failing]
    assert analyse(bars)["counts"]["Signals used"] == 0


def test_missing_sma_200_is_counted_and_never_treated_as_above():
    result = analyse(make_bars({"sma_200": 0.0}))
    assert result["counts"]["Not counted: other six conditions met, but under 200 weeks of history"] == 1
    assert result["sets"][ABOVE]["signals"].tolist() == [0] * 5


def test_above_version_and_simple_break_are_separate_sets():
    result = analyse(make_bars({"sma_200": 80.0}))
    assert result["sets"][MAIN]["signals"][0] == 0 and result["sets"][ABOVE]["signals"][0] == 1
    crossed = analyse(make_bars(before={"close": 96.0}, after=(89, 80, 93, 94, 90)))
    assert crossed["sets"][BREAK]["signals"][0] == 1


def test_difference_is_zero_against_itself():
    signals = analyse(make_bars())["signals"]
    table = difference(signals, signals)
    assert table[["Within", "Below", "Above"]].abs().to_numpy().max() == 0
    assert table["Below_margin"].max() == pytest.approx(0)
