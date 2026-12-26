"""Checks on the study code, using made-up bars. No database needed."""

import numpy as np
import pandas as pd

from .outcomes import add_outcomes
from .report import horizon_summary
from .signals import market_calendar, prepare

DATES = pd.bdate_range("2024-01-01", periods=12)


def _bars(symbol_id=1, dates=DATES, **overrides):
    n = len(dates)
    frame = pd.DataFrame({
        "symbol_id": symbol_id, "date": dates, "open": 100.0, "high": 101.0, "low": 99.0,
        "close": 100.0, "volume": 1000, "deliv_per": 40.0, "deliv_qty": 400,
        "ttl_trd_qnty": 1000, "bb_upper": 110.0,
    }, index=range(n))
    for column, values in overrides.items():
        for row, value in values.items():
            frame.loc[row, column] = value
    return frame


def _run(prices):
    sessions, _ = market_calendar(prices)
    bars = prepare(prices, sessions)
    return bars, add_outcomes(bars, sessions)


BREAKOUT = {"close": {3: 115.0, 4: 116.0, 5: 115.0, 6: 114.0, 7: 120.0},
            "volume": {3: 2000}, "deliv_per": {3: 50.0}}


def test_signal_and_outcomes_against_the_signal_close():
    _, days = _run(_bars(**BREAKOUT))
    signals = days[days["signal"]]
    assert list(signals["date"]) == [DATES[3]]
    row = signals.iloc[0]
    # 116 up, 115 unchanged, 114 down (though up on nothing), 120 up
    assert [row[f"up_{n}"] for n in (1, 2, 3, 4)] == [1, 0, 0, 1]
    assert row["flat_2"] == 1


def test_each_condition_is_required_and_strict():
    for column, value in (("close", 110.0), ("volume", 1000), ("deliv_per", 40.0),
                          ("deliv_per", 0.0), ("bb_upper", 0.0)):
        changes = {key: dict(values) for key, values in BREAKOUT.items()}
        changes.setdefault(column, {})[3] = value
        bars, _ = _run(_bars(**changes))
        assert bars["signal"].sum() == 0, (column, value)


def test_later_bars_do_not_change_past_signals():
    full = _bars(**BREAKOUT)
    early, _ = _run(full.iloc[:4])
    later, _ = _run(full)
    assert early["signal"].tolist() == later["signal"].iloc[:4].tolist()


def test_missing_and_future_bars_are_excluded():
    other = _bars(symbol_id=2)  # keeps the market open on every date
    third = _bars(symbol_id=3)
    stock = _bars(**BREAKOUT).drop(index=5)  # did not trade at T+2
    _, days = _run(pd.concat([stock, other, third]))
    row = days[days["signal"]].iloc[0]
    assert (row["status_2"], row["status_3"]) == ("no_bar", "ok")
    assert np.isnan(row["up_2"])
    _, days = _run(_bars(**BREAKOUT).iloc[:5])
    assert days[days["signal"]].iloc[0]["status_2"] == "not_yet"


def test_no_previous_session_means_no_signal():
    stock = _bars(**BREAKOUT).drop(index=2)
    bars, _ = _run(pd.concat([stock, _bars(symbol_id=2), _bars(symbol_id=3)]))
    assert bars["signal"].sum() == 0


def test_finds_a_planted_edge_and_none_in_noise():
    rng = np.random.default_rng(1)
    dates = pd.bdate_range("2022-01-03", periods=500)

    def market(boost):
        frames = []
        for symbol_id in range(1, 41):
            moves = rng.normal(0, 0.02, len(dates))
            fired = rng.random(len(dates)) < 0.05
            moves[1:] += boost * fired[:-1]  # the session after a signal
            close = 100 * np.exp(np.cumsum(moves))
            frames.append(pd.DataFrame({
                "symbol_id": symbol_id, "date": dates, "open": close, "high": close, "low": close,
                "close": close,
                "volume": np.where(fired, 3000, rng.integers(900, 1100, len(dates))),
                "deliv_per": np.where(fired, 90.0, rng.uniform(30, 40, len(dates))),
                "bb_upper": np.where(fired, close * 0.99, close * 1.01),
            }))
        _, days = _run(pd.concat(frames))
        return horizon_summary(days, days[days["signal"]]).set_index("horizon")

    assert market(0.01).loc["T+1", "edge_low"] > 0
    noise = market(0.0)
    assert (noise["edge_low"] <= 0).all()
