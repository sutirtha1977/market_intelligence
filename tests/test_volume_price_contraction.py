"""Volume and price contraction research: measurements, integrity and inference."""

from dataclasses import replace
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from research.volume_price_contraction.config import ResearchConfig
from research.volume_price_contraction.features import compute_bars, rolling_slope, window_features
from research.volume_price_contraction.models import Params, model_states, onsets
from research.volume_price_contraction.outcomes import CLASSES, compute_outcomes
from research.volume_price_contraction.panel import Panel, build_panel, completed, load_panel, weekly_panel
from research.volume_price_contraction.report import write_report
from research.volume_price_contraction.score import COMPONENTS, LABELS, classify, component_scores
from research.volume_price_contraction.screen import screen
from research.volume_price_contraction.statistics import (
    benjamini_hochberg,
    block_estimate,
    chronological_split,
    daily_ic,
    rank_by_date,
)
from research.volume_price_contraction.study import run_study
from services.market.session_service import IST

CONFIG = ResearchConfig()
PARAMS = Params(5, 0.7, 0.75)
WINDOW, BASELINE = 5, 20


def make_panel(close, spread, volume, timeframe="1d") -> Panel:
    """Panel from closes, high-low spread in %, and volume, each (dates, symbols)."""
    close, spread, volume = (np.asarray(x, float) for x in (close, spread, volume))
    count, symbols = close.shape
    half = close * spread / 200
    names = np.array([f"S{i}" for i in range(symbols)])
    empty = np.full(close.shape, np.nan)
    return Panel(
        timeframe, pd.bdate_range("2026-01-01", periods=count), np.arange(symbols), names, names,
        close - half / 4, close + half, close - half, close, volume, close, empty, empty,
        np.full(count, 25_000.0),
    )


def one_stock(volume_after=1.0, spread_after=1.0, step=0.0, bars=40, quiet=5):
    """Flat stock whose last `quiet` bars change volume, range and drift."""
    volume = np.full(bars, 1e6)
    spread = np.full(bars, 3.0)
    volume[-quiet:] *= volume_after
    spread[-quiet:] *= spread_after
    close = np.full(bars, 100.0)
    close[-quiet:] = 100 * (1 + step) ** np.arange(1, quiet + 1)
    return close[:, None], spread[:, None], volume[:, None]


def measure(panel, config=CONFIG):
    f = window_features(panel, compute_bars(panel, config), WINDOW, BASELINE, config)
    return f, model_states(f, PARAMS)


def random_market(symbols=60, bars=245, seed=0):
    rng = np.random.default_rng(seed)
    close = 200 * np.exp(np.cumsum(rng.normal(0, 0.015, (bars, symbols)), axis=0))
    spread = np.exp(rng.normal(np.log(2.5), 0.4, (bars, symbols)))
    volume = np.exp(rng.normal(np.log(1e6), 0.6, (bars, symbols)))
    return close, spread, volume


# ---------------------------------------------------------------- patterns

@pytest.mark.parametrize(("volume", "spread", "expected"), [
    (0.4, 0.4, "C"), (0.4, 1.0, "A"), (1.0, 0.4, "B"), (1.0, 1.0, None),
])
def test_states_separate_volume_and_price_contraction(volume, spread, expected):
    _, states = measure(make_panel(*one_stock(volume, spread)))
    assert {k for k in "ABC" if states[k][-1, 0]} == ({expected} if expected else set())


def test_ratios_match_hand_calculation():
    f, _ = measure(make_panel(*one_stock(0.4, 0.5)))
    assert f["volume_ratio"][-1, 0] == pytest.approx(0.4)
    assert f["range_ratio"][-1, 0] == pytest.approx(0.5)
    assert f["true_range_ratio"][-1, 0] == pytest.approx(0.5)
    assert f["persistence"][-1, 0] == 1


def test_falling_stock_is_labelled_drift_not_contraction():
    f, states = measure(make_panel(*one_stock(0.4, 0.4, step=-0.012)))
    assert LABELS[classify(f, PARAMS)[-1, 0]] == "Downward Price Drift"
    assert not states["D"][-1, 0]
    f, states = measure(make_panel(*one_stock(0.4, 0.4)))
    assert LABELS[classify(f, PARAMS)[-1, 0]] == "Strong Volume + Price Contraction"
    assert states["D"][-1, 0]


def test_single_volume_spike_is_tolerated_by_persistence():
    close, spread, volume = one_stock(0.3, 0.4)
    volume[-3] = 1.2e6
    f, states = measure(make_panel(close, spread, volume))
    assert states["M5"][-1, 0] and f["persistence"][-1, 0] == pytest.approx(0.8)


def test_one_quiet_bar_is_not_a_contraction():
    _, states = measure(make_panel(*one_stock(0.3, 0.3, quiet=1)))
    assert not states["C"][-1, 0]


def test_random_volume_rarely_qualifies():
    _, states = measure(make_panel(*random_market()))
    assert states["C"][30:].mean() < 0.05


def test_rolling_slope_matches_polyfit():
    x = np.random.default_rng(3).uniform(1, 2, (30, 1))
    expected = np.polyfit(np.arange(7), x[-7:, 0], 1)[0] * 6 / x[-7:, 0].mean()
    assert rolling_slope(x, 7)[-1, 0] == pytest.approx(expected)


# ---------------------------------------------------------------- data quality

def price_rows(volume, dates=None):
    dates = dates if dates is not None else pd.bdate_range("2026-01-01", periods=len(volume))
    return pd.DataFrame({
        "symbol_id": 1, "symbol": "AAA", "name": "Alpha", "date": dates, "open": 100.0,
        "high": 101.0, "low": 99.0, "close": 100.0, "adj_close": 50.0, "volume": volume,
        "rs": np.nan, "rs_ma": np.nan,
    })


def test_zero_and_missing_volume_count_as_untraded():
    rows = price_rows([1e6, 0, None, 1e6])
    other = price_rows([1e6] * 4).assign(symbol_id=2, symbol="BBB")
    index = pd.DataFrame({"date": rows["date"], "close": 25_000.0})
    panel = build_panel(pd.concat([rows, other]), index, "1d")
    assert np.isnan(panel.close[1:3, 0]).all() and np.isfinite(panel.close[:, 1]).all()
    assert panel.close[0, 0] == 50 and panel.high[0, 0] == 50.5  # adjusted
    assert panel.raw_close[0, 0] == 100


def test_halted_illiquid_cheap_or_broken_stocks_are_not_eligible():
    close, spread, volume = one_stock(0.4, 0.4)
    assert measure(make_panel(close, spread, volume))[1]["C"][-1, 0]
    assert not measure(make_panel(close, spread, volume / 1e4))[1]["C"][-1, 0]
    assert not measure(make_panel(close / 10, spread, volume * 100))[1]["C"][-1, 0]
    split = close.copy()
    split[:25] *= 2
    assert not measure(make_panel(split, spread, volume))[1]["C"][-1, 0]
    halted = close.copy()
    halted[20:26] = np.nan
    assert not measure(make_panel(halted, spread, volume))[1]["C"][-1, 0]


def test_short_history():
    panel = make_panel(*one_stock(0.4, 0.4, bars=20))
    assert not measure(panel)[1]["C"].any()
    with pytest.raises(ValueError, match="25 completed"):
        screen(panel, PARAMS, CONFIG)
    assert run_study(CONFIG, panel).verdict["status"] == "not testable"


@pytest.mark.parametrize(("timeframe", "bar", "now", "expected"), [
    ("1d", "2026-12-24", datetime(2026, 12, 24, 14, 0), False),
    ("1d", "2026-12-24", datetime(2026, 12, 24, 16, 0), True),
    ("1wk", "2026-12-21", datetime(2026, 12, 24, 16, 0), False),
    ("1wk", "2026-12-21", datetime(2026, 12, 25, 16, 0), True),
    ("1mo", "2026-12-01", datetime(2026, 12, 24, 16, 0), False),
    ("1mo", "2026-11-01", datetime(2026, 12, 24, 16, 0), True),
])
def test_incomplete_bars_are_recognised(timeframe, bar, now, expected):
    dates = pd.DatetimeIndex([bar])
    assert completed(dates, timeframe, now.replace(tzinfo=IST))[0] == expected


def test_weekly_bars_are_built_monday_to_friday():
    daily = make_panel(*random_market(symbols=2, bars=20))  # Thu 1 Jan to Wed 28 Jan
    weekly = weekly_panel(daily, CONFIG, datetime(2026, 1, 28, 18, 0, tzinfo=IST))
    assert [str(d.date()) for d in weekly.dates] == ["2026-01-05", "2026-01-12", "2026-01-19"]
    week = slice(2, 7)
    np.testing.assert_allclose(weekly.high[0], daily.high[week].max(axis=0))
    np.testing.assert_allclose(weekly.low[0], daily.low[week].min(axis=0))
    np.testing.assert_allclose(weekly.volume[0], daily.volume[week].sum(axis=0))
    np.testing.assert_allclose(weekly.open[0], daily.open[2])
    np.testing.assert_allclose(weekly.close[0], daily.close[6])


# ---------------------------------------------------------------- look-ahead

def test_signals_do_not_change_when_future_bars_arrive():
    panel = make_panel(*random_market(bars=120))
    full, states = measure(panel)
    early = panel.until(panel.dates[79])
    past, past_states = measure(early)
    assert len(early.dates) == 80
    for name, value in past.items():
        np.testing.assert_array_equal(value, full[name][:80], err_msg=name)
    for name, value in past_states.items():
        np.testing.assert_array_equal(value, states[name][:80], err_msg=name)
        np.testing.assert_array_equal(onsets(value, 10), onsets(states[name], 10)[:80])
    for name, value in component_scores(past).items():
        np.testing.assert_array_equal(value, component_scores(full)[name][:80], err_msg=name)


def test_as_of_screen_is_reproducible_after_new_data():
    panel = make_panel(*random_market(bars=120))
    changed = replace(panel, close=panel.close.copy(), volume=panel.volume.copy())
    changed.close[80:] *= 3
    changed.volume[80:] *= 9
    loose = Params(5, 1.0, 1.0)
    day = panel.dates[79]
    first = screen(panel.until(day), loose, CONFIG)
    assert len(first) and set(first["classification"]) <= set(LABELS)
    pd.testing.assert_frame_equal(first, screen(changed.until(day), loose, CONFIG))


def test_split_leaves_an_embargo():
    parts = chronological_split(245, 60, 10, (0.5, 0.2, 0.3))
    assert parts["validation"].start - parts["train"].stop == 10
    assert parts["test"].start - parts["validation"].stop == 10
    assert parts["test"].stop == 235


# ---------------------------------------------------------------- outcomes

@pytest.mark.parametrize(("path", "expected"), [
    ([106, 107, 108], "upside_expansion"), ([94, 93, 92], "downside_expansion"),
    ([100, 100, 100], "no_expansion"), ([102, 100, 100], "failed_upside"),
    ([98, 100, 100], "failed_downside"),
])
def test_outcome_classes(path, expected):
    close, spread, volume = one_stock(0.4, 0.4, bars=43, quiet=3)
    close[-3:, 0], spread[-3:], volume[-3:] = path, 1.2, 4e5
    panel = make_panel(close, spread, volume)
    bars = compute_bars(panel, CONFIG)
    f = window_features(panel, bars, WINDOW, BASELINE, CONFIG)
    f["window_high"][:], f["window_low"][:] = 101, 99
    out = compute_outcomes(panel, bars, f, 3, 1.0)
    assert CLASSES[out.kind[-4, 0]] == expected
    assert out.forward_return[-4, 0] == pytest.approx(path[-1] - 100)
    assert (out.kind[-3:] == -1).all()  # not yet observable


def test_episode_counts_once():
    state = np.array([[0, 1, 1, 1, 0, 1, 0, 0, 0, 1]], bool).T
    assert np.flatnonzero(onsets(state, 3)).tolist() == [1, 9]


# ---------------------------------------------------------------- statistics

def test_ranks_and_ic():
    x = np.array([[3.0, 1.0, 2.0, 2.0, np.nan]])
    ok = np.ones_like(x, bool)
    np.testing.assert_allclose(rank_by_date(x, ok)[0], [0.875, 0.125, 0.5, 0.5, np.nan])
    y = np.random.default_rng(0).normal(size=(3, 40))
    ok = np.ones_like(y, bool)
    np.testing.assert_allclose(daily_ic(y, np.exp(y), ok), 1)
    np.testing.assert_allclose(daily_ic(y, -y, ok), -1)


def test_block_interval_uses_student_t_over_blocks():
    daily = np.repeat([1.0, 2.0, 3.0, 4.0, 5.0], 10)
    estimate = block_estimate(daily, np.ones(50), 10)
    # Mean 3, standard error sqrt(2.5 / 5), t(4) = 2.776, t = 4.243
    assert estimate.mean == pytest.approx(3)
    assert estimate.high - 3 == pytest.approx(2.7764 * np.sqrt(0.5), abs=1e-3)
    assert estimate.p == pytest.approx(0.01324, abs=1e-4)
    half = block_estimate(daily, np.ones(50), 10, minus=(daily / 2, np.ones(50)))
    assert half.mean == pytest.approx(1.5)


def test_false_discovery_adjustment():
    np.testing.assert_allclose(
        benjamini_hochberg(np.array([0.01, 0.04, np.nan, 0.03])), [0.03, 0.04, np.nan, 0.04])


def test_study_finds_a_planted_edge_and_no_edge_in_noise():
    close, spread, volume = random_market(symbols=150, bars=245, seed=5)
    rng = np.random.default_rng(9)
    for s in range(150):  # quiet spells every ~35 bars
        for start in range(int(rng.integers(20, 55)), 235, 35):
            spread[start:start + 6, s] *= 0.4
            volume[start:start + 6, s] *= 0.35
    noise = run_study(CONFIG, make_panel(close, spread, volume))
    assert noise.verdict["status"] == "not supported"

    # Same bars, but every contraction is now followed by a rise.
    returns = np.diff(np.log(close), axis=0, prepend=np.log(close[:1]))
    _, states = measure(make_panel(close, spread, volume))
    for t, s in zip(*np.nonzero(onsets(states["C"], 10)), strict=True):
        returns[t + 1:t + 11, s] += 0.012
    planted = 200 * np.exp(np.cumsum(returns, axis=0))
    found = run_study(CONFIG, make_panel(planted, spread, volume))
    models = found.tables["models"]
    row = models.query("rule == 'starting values' and part == 'test' and model == 'C'").iloc[0]
    assert row["excess_low"] > 3
    assert found.verdict["status"] == "supported", found.verdict
    assert set(COMPONENTS) == {
        c[2:] for c in found.tables["scores"].columns if c.startswith("w_")}


@pytest.mark.parametrize(("timeframe", "bars"), [("1mo", 11), ("1wk", 50)])
def test_short_timeframes_are_described_but_not_validated(timeframe, bars, tmp_path):
    panel = make_panel(*random_market(bars=bars), timeframe=timeframe)
    result = run_study(CONFIG, panel)
    assert result.verdict["status"] == "not testable"
    assert not result.tables["models"].empty
    text = write_report([result], CONFIG, tmp_path, {}).read_text()
    assert "not testable" in text and (tmp_path / "summary.json").exists()


# ---------------------------------------------------------------- database

def test_load_uses_only_completed_bars_of_the_year(db):
    db("INSERT INTO yahoo_india_index_symbols (symbol, name) VALUES ('^NSEI', 'Nifty 50')")
    db("INSERT INTO yahoo_india_equity_symbols (symbol, name) VALUES ('AAA', 'Alpha')")
    for table in ("yahoo_india_equity", "yahoo_india_index"):
        db(f"""
            INSERT INTO {table}_price
                (symbol_id, timeframe, date, open, high, low, close, adj_close, volume)
            SELECT s.symbol_id, '1d', d::date, 100, 101, 99, 100, 100, 1000
            FROM {table}_symbols s, generate_series('2025-12-01'::date, '2026-03-31', '1 day') d
            WHERE EXTRACT(ISODOW FROM d) < 6
        """)
    open_session = load_panel(CONFIG, "1d", datetime(2026, 3, 20, 14, 0, tzinfo=IST))
    after_close = load_panel(CONFIG, "1d", datetime(2026, 3, 20, 16, 0, tzinfo=IST))
    assert open_session.dates[0] == pd.Timestamp("2026-01-01")
    assert open_session.dates[-1] == pd.Timestamp("2026-03-19")
    assert after_close.dates[-1] == pd.Timestamp("2026-03-20")
    assert (after_close.benchmark == 100).all()
