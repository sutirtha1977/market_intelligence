"""Checks on made-up bars. No database needed."""

import numpy as np
import pandas as pd

from .data import add_conditions, market_sessions, prepare
from .forward import add_excess, measure, simulate

DATES = pd.bdate_range("2021-01-01", periods=60)


def bars(symbol_id=1, **changes):
    n = len(DATES)
    frame = pd.DataFrame({
        "symbol_id": symbol_id, "date": DATES, "open": 200.0, "high": 202.0, "low": 198.0,
        "close": 200.0, "volume": 1000, "ttl_trd_qnty": 1000, "turnover_lacs": 500.0, "deliv_per": 40.0,
    }, index=range(n))
    for column, values in changes.items():
        for row, value in values.items():
            frame.loc[row, column] = value
    return frame


def run(frame):
    sessions = market_sessions(frame)
    prepared = prepare(frame, sessions)
    return prepared, add_excess(measure(prepared, sessions))


SPIKE = {"ttl_trd_qnty": {30: 5000}, "open": {31: 210.0}, "close": {33: 231.0},
         "high": {32: 252.0, 33: 232.0}, "low": {31: 189.0}}


def test_entry_exit_and_excursions():
    _, days = run(bars(**SPIKE))
    row = days.set_index("date").loc[DATES[30]]
    assert len(days) == 1
    assert np.isclose(row["ret_3"], 10.0) and np.isclose(row["close_ret_3"], 15.5)
    assert np.isclose(row["mfe_3"], 20.0) and np.isclose(row["mae_3"], -10.0)


def test_rules():
    for change in ({"close": {30: 100.0}}, {"ttl_trd_qnty": {30: 1000}}, {"deliv_per": {30: 0.0}}):
        merged = {**SPIKE, **{k: {**SPIKE.get(k, {}), **v} for k, v in change.items()}}
        assert run(bars(**merged))[0]["qualifying"].sum() == 0, change


def test_later_bars_do_not_change_qualification():
    full = bars(**SPIKE)
    early, _ = run(full.iloc[:31])
    later, _ = run(full)
    assert early["qualifying"].tolist() == later["qualifying"].iloc[:31].tolist()


def test_missing_exit_bar_is_left_out():
    stock = bars(**SPIKE).drop(index=33)
    _, days = run(pd.concat([stock, bars(2), bars(3)]))
    assert np.isnan(days["ret_3"].iloc[0]) and not np.isnan(days["ret_5"].iloc[0])


def test_exit_rules():
    frame = bars(ttl_trd_qnty={30: 5000}, high={32: 210.0}, low={33: 180.0})
    sessions = market_sessions(frame)
    prepared = prepare(frame, sessions)
    keep = prepared["qualifying"].to_numpy()
    results = dict(simulate(prepared, sessions, keep, [(3, None, 5), (8, 5, 5), (3, 5, 1)]))
    assert np.isclose(results[(3, None, 5)][0], 3.0)  # target hit on day 2
    assert np.isclose(results[(8, 5, 5)][0], -5.0)  # stopped on day 3
    assert np.isclose(results[(3, 5, 1)][0], 0.0)  # neither: close of day 1


def test_conditions_use_no_later_bars():
    full = bars()
    full["close"] = 200.0 + np.arange(len(full))
    short = full.iloc[:55]
    a_frame = add_conditions(prepare(short, market_sessions(short)))
    b_frame = add_conditions(prepare(full, market_sessions(full)))
    assert a_frame["market_up"].tolist() == b_frame["market_up"].iloc[:55].tolist()
