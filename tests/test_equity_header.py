"""Equity Data header: period returns and the 52-week range."""

import pandas as pd

from operations.ops_symbols.symbols_ops import period_returns, year_range


def test_period_returns_leave_short_history_blank():
    returns = dict(period_returns(pd.Series([100.0, 1, 1, 1, 1, 110.0])))
    assert round(returns["1 week"], 6) == 10
    assert returns["1 month"] is None


def test_year_range_prefers_the_profile_and_includes_the_last_close():
    history = pd.DataFrame({"low": [90.0], "high": [130.0], "close": [125.0]})
    profile = {"fiftyTwoWeekLow": 80, "fiftyTwoWeekHigh": 120}
    assert year_range(profile, history) == (80.0, 125.0)
    assert year_range({}, history) is None  # too little history to call it a year
