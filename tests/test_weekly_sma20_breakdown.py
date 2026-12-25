"""Weekly SMA 20 breakdown study: signals, classification and data handling."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from research.weekly_sma20_breakdown.data import add_sma, drop_unfinished, quality, weekly_from_daily
from research.weekly_sma20_breakdown.study import (
    add_context,
    add_outcomes,
    analyse,
    non_overlapping,
    summarize,
)


def make_bars(closes, symbol_id=1, start="2020-01-06"):
    """Weekly bars with a range of 2 either side of the close."""
    close = np.asarray(closes, float)
    bars = pd.DataFrame({
        "symbol_id": symbol_id, "symbol": f"S{symbol_id}",
        "date": pd.date_range(start, periods=len(close), freq="7D").astype("datetime64[ns]"),
        "open": close, "high": close + 2, "low": close - 2, "close": close, "volume": 1000.0,
    })
    return bars.assign(sma_20=add_sma(bars))


# 25 flat weeks, a break to 97 (range 95-99), then five known closes.
KNOWN = [100.0] * 25 + [97, 99, 95, 94.99, 99.01, 97]


def test_known_breakdown_and_boundaries():
    signals = analyse(make_bars(KNOWN))["signals"]
    row = signals.iloc[0]
    assert (row["date"], row["close"], row["low"], row["high"]) == (
        pd.Timestamp("2020-06-29"), 97, 95, 99)
    assert row["sma_20"] == pytest.approx((19 * 100 + 97) / 20)
    # Closes exactly on the low or high are within the range.
    assert [row[f"class_{k}w"] for k in range(1, 6)] == ["Within", "Within", "Below", "Above", "Within"]
    assert [row[f"close_{k}w"] for k in range(1, 6)] == KNOWN[26:]


def test_equal_to_sma_before_counts_and_staying_below_does_not_repeat():
    result = analyse(make_bars([100.0] * 25 + [97, 96, 95, 94, 93, 92, 91]))
    assert result["counts"]["Signals used"] == 1  # previous close == SMA counts


def test_warm_up_zero_sma_gives_no_signal():
    bars = make_bars([100.0] * 10 + [50.0] * 5)
    bars["sma_20"] = 0.0
    assert analyse(bars)["counts"]["Signals used"] == 0


def test_missing_future_weeks_are_unavailable_not_shifted():
    bars = make_bars(KNOWN).drop(index=27)  # second week after the signal
    row = analyse(bars)["signals"].iloc[0]
    assert row["class_1w"] == "Within" and pd.isna(row["class_2w"])
    assert pd.isna(row["class_3w"])  # the third bar on file is the fourth week
    recent = analyse(make_bars(KNOWN[:28]))
    assert recent["summary"]["valid"].tolist() == [1, 1, 0, 0, 0]


def test_missing_previous_week_and_overlapping_bars_are_excluded():
    counts = analyse(make_bars(KNOWN).drop(index=24))["counts"]
    assert counts["Excluded: the week before is missing"] == 1 and counts["Signals used"] == 0
    bars = make_bars(KNOWN)
    extra = bars.iloc[[15]].assign(date=bars["date"].iloc[15] + pd.Timedelta(days=3))
    mixed = pd.concat([bars, extra], ignore_index=True)
    counts = analyse(mixed)["counts"]
    assert counts["Excluded: overlapping weekly bars distort the SMA 20"] == 1
    assert quality(mixed.sort_values("date"))["Stocks with overlapping bars"] == 1


def test_duplicates_and_stock_boundaries():
    one, two = make_bars(KNOWN), make_bars(KNOWN, symbol_id=2)
    result = analyse(pd.concat([one, one, two], ignore_index=True))
    assert result["counts"]["Signals used"] == 2
    # The last bar of stock 1 must not borrow a close from stock 2.
    full = add_outcomes(add_context(pd.concat([one, two], ignore_index=True)))
    assert full.loc[len(one) - 1, "close_1w"] != full.loc[len(one) - 1, "close_1w"]


def test_signals_do_not_depend_on_later_bars():
    close = 100 + np.cumsum(np.random.default_rng(1).normal(0, 2, 300))
    full = add_context(make_bars(close))
    early = add_context(make_bars(close[:200]))
    pd.testing.assert_frame_equal(full.iloc[:200], early)


def test_percentages_add_up_and_match_a_plain_loop():
    rng = np.random.default_rng(3)
    bars = pd.concat([
        make_bars(200 * np.exp(np.cumsum(rng.normal(0, 0.03, 400))), symbol_id=i) for i in range(5)
    ], ignore_index=True)
    result = analyse(bars)
    expected = {k: {"Within": 0, "Below": 0, "Above": 0} for k in range(1, 6)}
    for _, stock in bars.groupby("symbol_id"):
        rows = stock.to_dict("records")
        for t in range(20, len(rows)):
            now, before = rows[t], rows[t - 1]
            if not (before["close"] >= before["sma_20"] and now["close"] < now["sma_20"]):
                continue
            for k in range(1, 6):
                if t + k < len(rows):
                    c = rows[t + k]["close"]
                    name = "Below" if c < now["low"] else "Above" if c > now["high"] else "Within"
                    expected[k][name] += 1
    for row in result["summary"].to_dict("records"):
        assert {c: row[f"{c.lower()}_count"] for c in expected[1]} == expected[row["weeks"]]
        assert sum(row[f"{c.lower()}_%"] for c in expected[1]) == pytest.approx(100)
    by_symbol = result["symbols"].groupby("weeks")["valid"].sum()
    assert by_symbol.tolist() == result["summary"]["valid"].tolist()


def test_non_overlapping_keeps_signals_more_than_five_weeks_apart():
    signals = make_bars([100.0] * 12).iloc[[0, 3, 5, 6, 11]]
    assert non_overlapping(signals).index.tolist() == [0, 6]
    assert summarize(analyse(make_bars(KNOWN))["signals"])["signals"].tolist() == [1] * 5


def test_weeks_are_rebuilt_monday_to_friday():
    days = pd.bdate_range("2026-01-05", periods=10).astype("datetime64[ns]")
    price = np.arange(10, 20, dtype=float)
    daily = pd.DataFrame({
        "symbol_id": 1, "symbol": "A", "date": days, "open": price, "high": price + 1,
        "low": price - 1, "close": price + 0.5, "volume": 10.0,
    })
    weeks = weekly_from_daily(daily)
    assert weeks[["open", "high", "low", "close", "volume"]].to_numpy().tolist() == [
        [10, 15, 9, 14.5, 50], [15, 20, 14, 19.5, 50]]
    assert len(drop_unfinished(weeks, date(2026, 1, 18))) == 1
    assert len(drop_unfinished(weeks, date(2026, 1, 19))) == 2
