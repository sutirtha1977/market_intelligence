"""Every choice that could influence a result, fixed before looking at outcomes."""

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

RESULTS_DIR = Path(__file__).parent / "results"


@dataclass(frozen=True)
class TimeframeConfig:
    """Windows and horizons, in bars of the timeframe."""

    windows: tuple[int, ...]
    min_baseline: int
    horizons: tuple[int, ...]
    primary_horizon: int
    baseline_multiple: int = 2

    def baseline(self, window: int) -> int:
        """Bars in the comparison period that ends just before the window."""
        return max(self.min_baseline, self.baseline_multiple * window)


TIMEFRAMES = {
    "1d": TimeframeConfig((3, 5, 7, 10, 15, 20), 20, (3, 5, 10, 15, 20), 10),
    "1wk": TimeframeConfig((3, 4, 6, 8, 12), 8, (3, 5, 10), 5),
    # Twelve monthly bars leave no room for a longer baseline.
    "1mo": TimeframeConfig((3, 4), 3, (3,), 3, baseline_multiple=1),
}


@dataclass(frozen=True)
class ResearchConfig:
    """Study settings. Defaults are the ones used for the published results."""

    year: int = 2026
    asset_key: str = "yahoo_india_equity"
    benchmark_key: str = "yahoo_india_index"
    include_incomplete: bool = False

    # Universe, judged only on data available at the signal date.
    min_price: float = 20.0
    min_median_turnover: float = 1e7  # rupees per daily bar over the baseline
    min_coverage: float = 0.9  # share of bars that actually traded
    max_abs_return: float = 0.35  # beyond NSE price bands: treat as a data break

    # Threshold grid. 1.0 means "no higher than the baseline".
    volume_thresholds: tuple[float, ...] = (0.6, 0.7, 0.8, 0.9)
    price_thresholds: tuple[float, ...] = (0.65, 0.75, 0.85, 0.95)
    # The brief's starting values, always reported without any tuning.
    illustrative: tuple[int, float, float] = (5, 0.70, 0.75)

    # Chronological split of signal dates, with an embargo between the parts.
    split: tuple[float, float, float] = (0.5, 0.2, 0.3)
    min_events: int = 100
    min_event_dates: int = 15
    shortlist: int = 5

    expansion_multiple: float = 1.0  # move past the range, in baseline true ranges
    timeframes: dict[str, TimeframeConfig] = field(default_factory=lambda: dict(TIMEFRAMES))

    @property
    def start(self) -> date:
        """First day of data. Nothing earlier is read, not even for warm-up."""
        return date(self.year, 1, 1)

    @property
    def end(self) -> date:
        """Last day of data."""
        return date(self.year, 12, 31)
