"""Run the historical study for one timeframe."""

import itertools
import time
import warnings
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from research.volume_price_contraction.config import ResearchConfig
from research.volume_price_contraction.features import Array, compute_bars, window_features
from research.volume_price_contraction.models import (
    MODEL_NAMES,
    Params,
    higher_timeframe_contraction,
    model_states,
    onsets,
)
from research.volume_price_contraction.outcomes import CLASSES, Outcomes, compute_outcomes
from research.volume_price_contraction.panel import Panel
from research.volume_price_contraction.score import (
    COMPONENTS,
    combine,
    component_scores,
    equal_weights,
    evidence_weights,
    optimized_weights,
)
from research.volume_price_contraction.statistics import (
    benjamini_hochberg,
    block_estimate,
    by_date,
    chronological_split,
    daily_ic,
    mean_ic,
    quick_t,
    summarize,
)

# Measurements compared one by one. Lower values mean contraction unless noted.
FEATURE_GROUPS = {
    "volume": (
        "volume_ratio", "volume_ratio_equal", "volume_ratio_sma20", "volume_ratio_sma50",
        "volume_median_ratio", "volume_slope", "volume_cv", "volume_low_share",
        "volume_down_streak",
    ),
    "price": (
        "range_ratio", "true_range_ratio", "body_ratio", "body_median_ratio", "wick_ratio",
        "small_body_share", "range_low_share", "width_ratio", "return_std_ratio",
        "abs_return_ratio", "range_slope", "true_range_slope", "abs_return_slope",
    ),
    "joint": ("joint_ratio", "relative_contraction", "persistence"),
    "quality": (
        "drift", "close_position", "higher_lows", "support_margin", "down_volume_ratio",
        "up_volume_ratio", "down_volume_shift", "down_range_ratio", "up_range_ratio",
        "excess_return", "stored_rs_gap",
    ),
}


@dataclass
class StudyResult:
    """Everything the report needs. Tables are empty when data was too short."""

    timeframe: str
    info: dict = field(default_factory=dict)
    verdict: dict = field(default_factory=dict)
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)


@dataclass(frozen=True)
class _Cell:
    params: Params
    sums: Array
    counts: Array


def _select(cells: list[_Cell], rows: slice, config: ResearchConfig) -> list[tuple[float, _Cell]]:
    """Cells with enough events in `rows`, best t-statistic first."""
    ranked = [
        (quick_t(cell.sums[rows], cell.counts[rows]), cell) for cell in cells
        if cell.counts[rows].sum() >= config.min_events
        and (cell.counts[rows] > 0).sum() >= config.min_event_dates
    ]
    return sorted((r for r in ranked if np.isfinite(r[0])), key=lambda r: -r[0])


def _choose(
    cells: list[_Cell], parts: dict[str, slice], config: ResearchConfig
) -> tuple[Params | None, pd.DataFrame]:
    """Shortlist on training data, then pick on validation. Test is never read."""
    shortlist = _select(cells, parts["train"], config)[: config.shortlist]
    v = parts["validation"]
    rows = [
        {
            **asdict(cell.params), "train_t": t, "train_events": cell.counts[parts["train"]].sum(),
            "train_excess_%": cell.sums[parts["train"]].sum() / cell.counts[parts["train"]].sum(),
            "validation_t": quick_t(cell.sums[v], cell.counts[v]),
            "validation_events": cell.counts[v].sum(),
            "validation_excess_%": cell.sums[v].sum() / max(cell.counts[v].sum(), 1),
        }
        for t, cell in shortlist
    ]
    table = pd.DataFrame(rows)
    if table.empty or table["validation_t"].isna().all():
        return (shortlist[0][1].params if shortlist else None), table
    return shortlist[int(table["validation_t"].idxmax())][1].params, table


def _walk_forward(
    cells: list[_Cell], dates: pd.DatetimeIndex, first: int, last: int, horizon: int,
    config: ResearchConfig,
) -> tuple[pd.DataFrame, dict]:
    """Re-select each month on all earlier, fully observed data; score that month."""
    sums, counts = np.zeros(len(dates)), np.zeros(len(dates))
    rows = []
    month = dates.to_period("M")
    for period in month[first:last].unique():
        inside = np.flatnonzero(month == period)
        inside = inside[(inside >= first) & (inside < last)]
        history = slice(first, max(first, inside[0] - horizon))
        if history.stop - history.start < 40:
            continue
        ranked = _select(cells, history, config)
        if not ranked:
            continue
        cell = ranked[0][1]
        sums[inside], counts[inside] = cell.sums[inside], cell.counts[inside]
        n = cell.counts[inside].sum()
        rows.append({
            "month": str(period), **asdict(cell.params), "events": n,
            "excess_%": cell.sums[inside].sum() / n if n else np.nan,
        })
    if not rows:
        return pd.DataFrame(), {}
    start = np.flatnonzero(month == pd.Period(rows[0]["month"], "M"))[0]
    estimate = block_estimate(sums[start:last], counts[start:last], horizon)
    return pd.DataFrame(rows), asdict(estimate)


def _regimes(panel: Panel) -> dict[str, Array]:
    """Market state per date, from the benchmark up to that date only."""
    index = pd.Series(panel.benchmark)
    lookback = {"1d": 20, "1wk": 4, "1mo": 2}[panel.timeframe]
    trend = (index / index.shift(lookback) - 1).to_numpy()
    swing = index.pct_change().rolling(lookback).std()
    typical = swing.expanding(min_periods=lookback).median()
    known = (swing.notna() & typical.notna()).to_numpy()
    return {
        "Nifty rising": trend > 0, "Nifty falling": trend <= 0,
        "Calm market": known & (swing <= typical).to_numpy(),
        "Volatile market": known & (swing > typical).to_numpy(),
    }


def run_study(
    config: ResearchConfig, panel: Panel, higher: dict[str, Panel] | None = None
) -> StudyResult:
    """Features, thresholds, models, scores and verdict for one timeframe."""
    clock = time.perf_counter()
    settings = config.timeframes[panel.timeframe]
    horizon = settings.primary_horizon
    dates, count = panel.dates, len(panel.dates)
    bars = compute_bars(panel, config)
    result = StudyResult(panel.timeframe)
    result.info = {
        "bars": count, "first": str(dates[0].date()), "last": str(dates[-1].date()),
        "symbols": len(panel.symbols), "horizon": horizon,
        "price_rows": int(np.isfinite(panel.close).sum()),
    }

    windows = [w for w in settings.windows if w + settings.baseline(w) + horizon < count]
    if not windows:
        result.verdict = {"status": "not testable", "reason": "Too few completed bars."}
        return result
    # One common start, so every window is judged on the same dates.
    short = [w for w in windows if w + settings.baseline(w) <= count // 3]
    longest = max(short, default=windows[0])
    first = longest + settings.baseline(longest)
    windows = [w for w in windows if w <= longest]
    parts = chronological_split(count, first, horizon, config.split)
    last = count - horizon
    result.info |= {
        "windows": list(windows),
        "windows_skipped": [w for w in settings.windows if w not in windows],
        "parts": {
            k: [str(dates[s.start].date()), str(dates[s.stop - 1].date())] for k, s in parts.items()
        },
    }

    def measure(window: int, at: int = horizon) -> tuple[dict[str, Array], Outcomes]:
        f = window_features(panel, bars, window, settings.baseline(window), config)
        return f, compute_outcomes(panel, bars, f, at, config.expansion_multiple)

    # 1. Each measurement on its own, and the threshold grid
    single, cells = [], []
    history = parts["train"] if parts else slice(first, last)
    for window in windows:
        f, out = measure(window)
        for group, names in FEATURE_GROUPS.items():
            for name in names:
                row = {"group": group, "feature": name, "window": window}
                spans = parts or {"all": history}
                for part, rows in spans.items():
                    ic = daily_ic(f[name][rows], out.excess_return[rows], f["eligible"][rows])
                    estimate = mean_ic(ic, horizon)
                    row |= {f"{part}_ic": estimate.mean, f"{part}_p": estimate.p}
                # Does contraction precede larger moves in either direction?
                size = daily_ic(
                    f[name][history], out.volatility[history], f["eligible"][history])
                row["volatility_ic"] = np.nanmean(size) if np.isfinite(size).any() else np.nan
                single.append(row)
        for volume, price in itertools.product(config.volume_thresholds, config.price_thresholds):
            params = Params(window, volume, price)
            events = onsets(model_states(f, params)["C"], horizon)
            cells.append(_Cell(params, *by_date(out.excess_return, events)))
    table = pd.DataFrame(single)
    for part in parts or {"all": history}:
        table[f"{part}_q"] = benjamini_hochberg(table[f"{part}_p"].to_numpy())
    result.tables["features"] = table

    # 2. Thresholds: train -> validation, plus monthly walk-forward
    window, volume, price = config.illustrative
    if window not in windows:
        window = windows[-1]
    fixed, chosen = Params(window, volume, price), None
    if parts:
        chosen, result.tables["selection"] = _choose(cells, parts, config)
        result.tables["grid"] = pd.DataFrame([
            {
                **asdict(c.params), "events": c.counts[history].sum(),
                "excess_%": c.sums[history].sum() / max(c.counts[history].sum(), 1),
                "t": quick_t(c.sums[history], c.counts[history]),
            } for c in cells
        ])
        walk, estimate = _walk_forward(cells, dates, first, last, horizon, config)
        result.tables["walk_forward"], result.info["walk_forward"] = walk, estimate

    # 3. Models at the starting values and at the chosen thresholds
    regimes = _regimes(panel)
    result.info["eligible_stocks_per_date"] = 0.0
    rows, contrasts, by_regime, by_horizon, events_out = [], [], [], [], []
    tests: dict[str, dict] = {}
    spans = {**(parts or {}), "all": slice(first, last)}
    rules = {"starting values": fixed} | ({"chosen": chosen} if chosen else {})
    for rule, params in rules.items():
        f, out = measure(params.window)
        context = {}
        for name, key in (("1wk", "weekly"), ("1mo", "monthly")):
            if higher and name in higher:
                other = higher[name]
                base = config.timeframes[name]
                w = base.windows[0]
                context[key] = higher_timeframe_contraction(
                    panel, other, w, base.baseline(w), config)
        events = {k: onsets(s, horizon) for k, s in model_states(f, params, context).items()}
        usable = f["eligible"] & (out.kind >= 0)
        result.info["eligible_stocks_per_date"] = float(f["eligible"][first:].sum(axis=1).mean())
        for part, span in spans.items():
            within = np.zeros(count, dtype=bool)
            within[span] = True
            mask = within[:, None]
            base_row = summarize(usable & mask, out, horizon)
            rows.append({
                "rule": rule, "part": part, "model": "All", "name": "All eligible stocks", **base_row,
            })
            for model, event in events.items():
                rows.append({
                    "rule": rule, "part": part, "model": model, "name": MODEL_NAMES[model],
                    **summarize(event & mask, out, horizon),
                })
            joint = by_date(out.excess_return[span], events["C"][span])
            for other in [m for m in events if m != "C"]:
                side = by_date(out.excess_return[span], events[other][span])
                # Positive = the variant did better than plain C, except A and
                # B where positive = the combination did better.
                left, right = (joint, side) if other in "AB" else (side, joint)
                estimate = block_estimate(*left, horizon, minus=right)
                label = f"C minus {other}" if other in "AB" else f"{other} minus C"
                contrasts.append({"rule": rule, "part": part, "contrast": label, **asdict(estimate)})
        for label, state in regimes.items():
            mask = state[:, None] & np.zeros((count, 1), dtype=bool)
            mask[spans["all"]] = state[spans["all"], None]
            for model in ("All", "A", "B", "C"):
                chosen_events = usable if model == "All" else events[model]
                by_regime.append({
                    "rule": rule, "regime": label, "model": model,
                    **summarize(chosen_events & mask, out, horizon),
                })
        for at in settings.horizons:
            if first + at >= count:
                continue
            later = compute_outcomes(panel, bars, f, at, config.expansion_multiple)
            mask = np.zeros((count, 1), dtype=bool)
            mask[first:count - at] = True
            for model in ("All", "A", "B", "C"):
                chosen_events = (f["eligible"] if model == "All" else events[model]) & mask
                by_horizon.append({
                    "rule": rule, "horizon": at, "model": model,
                    **summarize(chosen_events, later, at),
                })
        events_out.append(_event_rows(rule, panel, f, out, events["C"], first))
        tests[rule] = {"params": params, "features": f, "outcomes": out}
    result.tables |= {
        "models": pd.DataFrame(rows), "contrasts": pd.DataFrame(contrasts),
        "regimes": pd.DataFrame(by_regime), "horizons": pd.DataFrame(by_horizon),
        "events": pd.concat(events_out, ignore_index=True),
    }

    # 4. Composite score, fitted on train/validation and judged on test
    if parts:
        used = tests["chosen" if chosen else "starting values"]
        f, out = used["features"], used["outcomes"]
        target, ok = out.excess_return, f["eligible"]
        components = component_scores(f)
        schemes = {
            "equal": equal_weights(),
            "evidence": evidence_weights(components, target, ok, parts["train"]),
            "optimized": optimized_weights(
                components, target, ok, parts["train"], parts["validation"]),
        }
        scored = []
        test = parts["test"]
        for name, weights in schemes.items():
            score = combine(components, weights)
            estimate = mean_ic(daily_ic(score[test], target[test], ok[test]), horizon)
            row = {"scheme": name, "test_ic": estimate.mean, "ic_low": estimate.low,
                   "ic_high": estimate.high, "p": estimate.p}
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)  # warm-up dates are empty
                cut = np.nanpercentile(np.where(ok, score, np.nan), [20, 80], axis=1)
            for label, side in (
                ("top_fifth", score >= cut[1][:, None]), ("bottom_fifth", score <= cut[0][:, None])
            ):
                sums, n = by_date(target[test], (side & ok)[test])
                row[f"{label}_excess_%"] = sums.sum() / max(n.sum(), 1)
            scored.append(row | {f"w_{k}": weights[k] for k in COMPONENTS})
        result.tables["scores"] = pd.DataFrame(scored)

    result.info["chosen"] = asdict(chosen) if chosen else None
    result.info["starting"] = asdict(fixed)
    result.verdict = _verdict(result, bool(parts))
    result.info["seconds"] = round(time.perf_counter() - clock, 1)
    return result


def _event_rows(
    rule: str, panel: Panel, f: dict[str, Array], out: Outcomes, events: Array, first: int
) -> pd.DataFrame:
    t, s = np.nonzero(events)
    t, s = t[t >= first], s[t >= first]
    kind = out.kind[t, s]
    return pd.DataFrame({
        "rule": rule, "date": panel.dates[t].date, "symbol": panel.symbols[s],
        "volume_ratio": f["volume_ratio"][t, s], "range_ratio": f["range_ratio"][t, s],
        "true_range_ratio": f["true_range_ratio"][t, s],
        "outcome": np.where(kind >= 0, np.array(CLASSES)[np.maximum(kind, 0)], "pending"),
        "forward_return_%": out.forward_return[t, s], "excess_return_%": out.excess_return[t, s],
        "mfe_%": out.mfe[t, s], "mae_%": out.mae[t, s], "bars_to_break": out.bars_to_break[t, s],
    })


def _verdict(result: StudyResult, split: bool) -> dict:
    """Apply rules that were written down before any outcome was seen.

    Supported needs, on test data: positive excess return, better than volume
    alone and than price alone (all with 95% intervals above zero), and a
    positive walk-forward result.
    """
    if result.info["eligible_stocks_per_date"] < 30:
        return {
            "status": "not testable",
            "reason": "Almost no stock passed the data checks. Look for a data problem first.",
        }
    if not split:
        return {
            "status": "not testable",
            "reason": "Too few 2026 bars for separate training, validation and test periods. "
                      "The tables describe the year; they do not validate anything.",
        }
    if not result.info["chosen"]:
        return {"status": "not testable", "reason": "No threshold set had enough training events."}
    models, contrasts = result.tables["models"], result.tables["contrasts"]
    test = models.query("rule == 'chosen' and part == 'test' and model == 'C'").iloc[0]
    better = contrasts.query("rule == 'chosen' and part == 'test'").set_index("contrast")["low"]
    walk = result.info.get("walk_forward") or {}
    checks = {
        "Beat the average stock on test data": bool(test.get("excess_low", np.nan) > 0),
        "Beat volume contraction alone": bool(better["C minus A"] > 0),
        "Beat price contraction alone": bool(better["C minus B"] > 0),
        "Positive in the monthly walk-forward": bool(walk.get("low", np.nan) > 0),
    }
    if all(checks.values()):
        status, reason = "supported", "All four checks passed on data not used for selection."
    elif test.get("excess_high", np.nan) < 0:
        status, reason = "contradicted", "Signals did reliably worse than the average stock."
    else:
        status = "not supported"
        reason = f"{sum(checks.values())} of 4 checks passed. No reliable edge was shown."
    return {"status": status, "reason": reason, "checks": checks}
