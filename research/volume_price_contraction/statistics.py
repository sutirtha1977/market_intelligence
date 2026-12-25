"""Inference that respects overlapping horizons and same-day correlation."""

from dataclasses import dataclass

import numpy as np

from research.volume_price_contraction.features import Array
from research.volume_price_contraction.outcomes import CLASSES, Outcomes


@dataclass(frozen=True)
class Estimate:
    """A mean with a 95% interval and two-sided p-value."""

    mean: float
    low: float
    high: float
    p: float


NO_ESTIMATE = Estimate(np.nan, np.nan, np.nan, np.nan)


def chronological_split(
    count: int, first: int, horizon: int, shares: tuple[float, float, float]
) -> dict[str, slice]:
    """Train, validation and test rows with `horizon` rows dropped between them.

    Dropping them means no training outcome overlaps a later part.
    """
    last = count - horizon  # rows after this have no complete outcome
    usable = last - first - 2 * horizon
    if usable < 30:
        return {}
    train = first + int(usable * shares[0])
    validation = train + horizon + int(usable * shares[1])
    return {
        "train": slice(first, train),
        "validation": slice(train + horizon, validation),
        "test": slice(validation + horizon, last),
    }


def by_date(values: Array, mask: Array) -> tuple[Array, Array]:
    """Sum and count of the masked values on each date."""
    use = mask & np.isfinite(values)
    return np.where(use, values, 0.0).sum(axis=1), use.sum(axis=1).astype(float)


def _t_two_sided(t: float, df: int) -> float:
    """Two-sided Student-t p-value by integrating the density over its angle."""
    angle = np.linspace(0, np.arctan(abs(t) / np.sqrt(df)), 2001)
    whole = np.linspace(0, np.pi / 2, 2001)
    area = np.trapezoid(np.cos(angle) ** (df - 1), angle)
    return float(max(0.0, 1 - area / np.trapezoid(np.cos(whole) ** (df - 1), whole)))


def _t_critical(df: int) -> float:
    """Student-t multiplier for a 95% interval, by bisection."""
    low, high = 0.0, 100.0
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if _t_two_sided(middle, df) > 0.05 else (low, middle)
    return high


def block_estimate(
    sums: Array, counts: Array, block: int, minus: tuple[Array, Array] | None = None
) -> Estimate:
    """Event-weighted mean, or difference of two, with a block-robust t interval.

    Dates are grouped into consecutive blocks as long as the horizon. Stocks
    move together and neighbouring outcomes share future bars, so the blocks,
    not the events, count as observations: 300 events over 50 days with a
    10-day horizon are 5 observations. A bootstrap was tried first and gave
    intervals that were too narrow with so few blocks.
    """
    groups = max(1, len(sums) // block)
    index = np.minimum(np.arange(len(sums)) // block, groups - 1)
    point, influence, used = 0.0, np.zeros(groups), groups
    for sign, (s, c) in zip((1, -1), [(sums, counts), minus or (None, None)], strict=True):
        if s is None:
            continue
        total = c.sum()
        if total == 0:
            return NO_ESTIMATE
        mean = s.sum() / total
        point += sign * mean
        influence += sign * np.bincount(index, s - mean * c, groups) / total
        used = min(used, int((np.bincount(index, c, groups) > 0).sum()))
    only_mean = Estimate(round(float(point), 12), np.nan, np.nan, np.nan)
    if used < 4:  # too few blocks for an interval
        return only_mean
    error = float(np.sqrt(used / (used - 1) * (influence**2).sum()))
    if error < 1e-12:  # nothing varies, e.g. the average stock against itself
        return only_mean
    margin = _t_critical(used - 1) * error
    return Estimate(
        float(point), float(point - margin), float(point + margin),
        _t_two_sided(point / error, used - 1),
    )


def quick_t(sums: Array, counts: Array) -> float:
    """t-statistic over date means. For ranking grid cells only."""
    days = counts > 0
    if days.sum() < 5:
        return np.nan
    daily = sums[days] / counts[days]
    spread = daily.std(ddof=1)
    return float(daily.mean() / spread * np.sqrt(len(daily))) if spread > 0 else np.nan


def benjamini_hochberg(p: Array) -> Array:
    """Adjusted p-values controlling the false discovery rate."""
    p = np.asarray(p, float)
    out = np.full(len(p), np.nan)
    known = np.flatnonzero(np.isfinite(p))
    order = known[np.argsort(p[known])]
    scaled = p[order] * len(order) / np.arange(1, len(order) + 1)
    out[order] = np.minimum(1.0, np.minimum.accumulate(scaled[::-1])[::-1])
    return out


def summarize(mask: Array, outcomes: Outcomes, block: int) -> dict:
    """The full outcome table row for one set of events."""
    use = mask & (outcomes.kind >= 0)
    n = int(use.sum())
    row: dict[str, float] = {"events": n, "dates": int(use.any(axis=1).sum())}
    if n == 0:
        return row
    kinds = outcomes.kind[use]
    for code, name in enumerate(CLASSES):
        row[f"{name}_%"] = (kinds == code).mean() * 100
    ups, downs = np.isin(kinds, (1, 3)).sum(), np.isin(kinds, (2, 4)).sum()
    row["first_break_up_%"] = ups / (ups + downs) * 100 if ups + downs else np.nan
    row["mean_return_%"] = outcomes.forward_return[use].mean()
    row["median_return_%"] = np.median(outcomes.forward_return[use])
    row["median_excess_%"] = np.nanmedian(outcomes.excess_return[use])
    row["median_mfe_%"] = np.median(outcomes.mfe[use])
    row["median_mae_%"] = np.median(outcomes.mae[use])
    broke = outcomes.bars_to_break[use]
    row["median_bars_to_break"] = np.nanmedian(broke) if np.isfinite(broke).any() else np.nan
    row["later_volatility_x"] = np.median(outcomes.volatility[use])
    estimate = block_estimate(*by_date(outcomes.excess_return, use), block)
    row |= {
        "excess_%": estimate.mean, "excess_low": estimate.low,
        "excess_high": estimate.high, "p": estimate.p,
    }
    return row


def rank_by_date(x: Array, eligible: Array) -> Array:
    """Percentile rank (0 to 1) among eligible stocks on each date."""
    values = np.where(eligible & np.isfinite(x), x, np.nan)
    order = np.argsort(np.where(np.isfinite(values), values, np.inf), axis=1, kind="stable")
    ranks = np.empty_like(order, dtype=float)
    np.put_along_axis(ranks, order, np.broadcast_to(np.arange(x.shape[1], dtype=float), x.shape), 1)
    # Ties share an average rank, so constant inputs carry no information.
    ordered = np.take_along_axis(values, order, axis=1)
    for t in range(len(x)):
        row = ordered[t][np.isfinite(ordered[t])]
        if len(row) and len(np.unique(row)) < len(row):
            _, inverse, sizes = np.unique(row, return_inverse=True, return_counts=True)
            ends = np.cumsum(sizes)
            ranks[t, order[t, : len(row)]] = (ends - (sizes + 1) / 2)[inverse]
    n = np.isfinite(values).sum(axis=1, keepdims=True)
    return np.where(np.isfinite(values), (ranks + 0.5) / np.maximum(n, 1), np.nan)


def daily_ic(x: Array, y: Array, eligible: Array, minimum: int = 30) -> Array:
    """Spearman correlation across stocks, one value per date."""
    both = eligible & np.isfinite(x) & np.isfinite(y)
    a, b = rank_by_date(x, both), rank_by_date(y, both)
    n = both.sum(axis=1)
    safe = np.maximum(n, 1)[:, None]
    a = np.where(both, a, 0) - np.where(both, np.nansum(np.where(both, a, 0), 1, keepdims=True) / safe, 0)
    b = np.where(both, b, 0) - np.where(both, np.nansum(np.where(both, b, 0), 1, keepdims=True) / safe, 0)
    with np.errstate(invalid="ignore", divide="ignore"):
        ic = (a * b).sum(1) / np.sqrt((a**2).sum(1) * (b**2).sum(1))
    return np.where(n >= minimum, ic, np.nan)


def mean_ic(ic: Array, block: int) -> Estimate:
    """Average daily IC with a block-robust interval."""
    known = np.isfinite(ic)
    return block_estimate(np.where(known, ic, 0.0), known.astype(float), block)
