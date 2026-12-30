"""Checks on the research code, using synthetic prices only."""

import numpy as np

from research.sma_trend_support.engine import detect, shuffle_bars, sma


def simulate(rng, bars=900, cols=60, support=None, strength=0.0):
    """Random walk with drift; optionally pushed up when close to its own SMA."""
    close = np.full((bars, cols), 100.0)
    for t in range(1, bars):
        push = 0.0
        if support and t > support:
            gap = np.log(close[t - 1] / close[t - support : t].mean(axis=0))
            push = np.where(np.abs(gap) < 0.04, strength, 0.0)
        close[t] = close[t - 1] * np.exp(0.002 + push + rng.normal(0, 0.035, cols))
    wiggle = np.abs(rng.normal(0, 0.015, (2, bars, cols)))
    return close * np.exp(wiggle[0]), close * np.exp(-wiggle[1]), close


def excess(rng, prices, n):
    era = np.zeros(prices[2].shape, int)
    real = detect(*prices, n)[3].mean()
    chance = detect(*shuffle_bars(*prices, era, 8, 10, rng), n)[3].mean()
    return real - chance


def test_sma_matches_direct_average():
    close = np.random.default_rng(0).normal(100, 5, (60, 3))
    close[:15, 1] = np.nan
    line = sma(close, 10)
    assert np.isnan(line[23, 1]) and np.isclose(line[24, 1], close[15:25, 1].mean())
    assert np.isclose(line[40, 0], close[31:41, 0].mean())


def test_future_bars_do_not_change_past_events():
    prices = simulate(np.random.default_rng(1))
    full = detect(*prices, 30)
    cut = detect(*(p[:600] for p in prices), 30)
    early = full[2] < 600
    assert {tuple(e) for e in np.array(full)[:, early].T} == {tuple(e) for e in np.array(cut).T}


def test_finds_planted_support_at_the_right_period():
    rng = np.random.default_rng(2)
    prices = simulate(rng, support=40, strength=0.02)
    assert excess(rng, prices, 40) > 0.08


def test_no_support_gives_no_excess():
    rng = np.random.default_rng(3)
    values = [excess(rng, simulate(rng), 40) for _ in range(8)]
    assert abs(np.mean(values)) < 0.03
