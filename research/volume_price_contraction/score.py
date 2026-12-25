"""Composite 0-100 contraction score and research labels."""

import numpy as np

from research.volume_price_contraction.features import Array
from research.volume_price_contraction.models import Params
from research.volume_price_contraction.statistics import daily_ic, rank_by_date

# Component -> what it measures. Every component is 0-100, higher = more of it.
COMPONENTS = {
    "volume": "Volume below its baseline",
    "range": "High-low range below its baseline",
    "true_range": "True range below its baseline",
    "persistence": "Share of bars with both low volume and narrow range",
    "selling_pressure": "Smaller share of volume on down days than before",
    "relative_strength": "Return above Nifty 50 over the window",
    "stability": "Little net drift relative to normal movement",
}

LABELS = (
    "Weak / Unreliable Contraction", "Volume Contraction Only", "Price Contraction Only",
    "Moderate Volume + Price Contraction", "Strong Volume + Price Contraction",
    "Possible Distribution", "Downward Price Drift",
)


def component_scores(f: dict[str, Array]) -> dict[str, Array]:
    """Percentile of each stock among eligible stocks on the same date.

    Ranks put every component on one scale without choosing cut-offs, and a
    market-wide slowdown cannot lift every score at once.
    """
    raw = {
        "volume": -f["volume_ratio"],
        "range": -f["range_ratio"],
        "true_range": -f["true_range_ratio"],
        "persistence": f["persistence"],
        "selling_pressure": -f["down_volume_shift"],
        "relative_strength": f["excess_return"],
        "stability": -np.abs(f["drift"]),
    }
    return {name: rank_by_date(x, f["eligible"]) * 100 for name, x in raw.items()}


def combine(components: dict[str, Array], weights: dict[str, float]) -> Array:
    """Weighted average. A missing component leaves the score missing."""
    total = sum(weights.values())
    return sum(components[name] * weight for name, weight in weights.items() if weight) / total


def equal_weights() -> dict[str, float]:
    """One seventh each."""
    return dict.fromkeys(COMPONENTS, 1 / len(COMPONENTS))


def evidence_weights(
    components: dict[str, Array], target: Array, eligible: Array, rows: slice
) -> dict[str, float]:
    """Weight in proportion to the training IC t-statistic, ignoring negatives.

    A component that pointed the wrong way in training gets zero rather than
    being flipped: flipping would change what the score means.
    """
    weights = {}
    for name, x in components.items():
        ic = daily_ic(x[rows], target[rows], eligible[rows])
        ic = ic[np.isfinite(ic)]
        spread = ic.std(ddof=1) if len(ic) > 2 else 0
        weights[name] = max(0.0, ic.mean() / spread * np.sqrt(len(ic))) if spread > 0 else 0.0
    total = sum(weights.values())
    return {k: v / total for k, v in weights.items()} if total else equal_weights()


def optimized_weights(
    components: dict[str, Array], target: Array, eligible: Array, train: slice, validation: slice
) -> dict[str, float]:
    """Non-negative ridge fit on training ranks; the penalty is set on validation."""
    names = list(COMPONENTS)
    y = rank_by_date(target, eligible & np.isfinite(target))
    x = np.stack([components[name] / 100 for name in names], axis=-1)
    use = eligible & np.isfinite(y) & np.isfinite(x).all(axis=-1)
    rows = np.zeros_like(use)
    rows[train] = use[train]
    if rows.sum() < 200:
        return equal_weights()
    a, b = x[rows] - x[rows].mean(axis=0), y[rows] - y[rows].mean()
    gram, moment = a.T @ a / len(a), a.T @ b / len(b)

    best, best_ic = equal_weights(), -np.inf
    for penalty in (0.001, 0.01, 0.1, 1.0):
        beta = np.zeros(len(names))
        for _ in range(500):  # coordinate descent keeps weights non-negative
            for j in range(len(names)):
                rest = moment[j] - gram[j] @ beta + gram[j, j] * beta[j]
                beta[j] = max(0.0, rest / (gram[j, j] + penalty))
        if beta.sum() <= 0:
            continue
        weights = dict(zip(names, beta / beta.sum(), strict=True))
        ic = np.nanmean(daily_ic(
            combine(components, weights)[validation], target[validation], eligible[validation]
        ))
        if ic > best_ic:
            best, best_ic = weights, ic
    return best


def classify(f: dict[str, Array], params: Params) -> Array:
    """Label index into LABELS. Warnings take priority over contraction labels.

    Strong needs both ratios a further 15% below the thresholds, plus 60% of
    bars individually quiet. These cut-offs describe degree; they are not
    fitted to outcomes.
    """
    volume = f["volume_ratio"] < params.volume
    price = (f["true_range_ratio"] < params.price) & (f["range_ratio"] < 1)
    strong = (
        (f["volume_ratio"] < 0.85 * params.volume)
        & (f["true_range_ratio"] < 0.85 * params.price) & (f["persistence"] >= 0.6)
    )
    contracting = volume | price
    return np.select(
        [
            contracting & (f["drift"] < -0.75),
            contracting & (f["down_volume_shift"] > 0.15) & (f["close_position"] < 0.4),
            volume & price & strong, volume & price, price, volume,
        ],
        [6, 5, 4, 3, 2, 1], default=0,
    )
