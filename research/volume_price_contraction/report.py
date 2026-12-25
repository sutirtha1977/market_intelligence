"""Write study results as Markdown, CSV and JSON."""

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import pandas as pd

from research.volume_price_contraction.config import ResearchConfig
from research.volume_price_contraction.study import StudyResult

LABEL = {"1d": "Daily", "1wk": "Weekly", "1mo": "Monthly"}
MODEL_COLUMNS = {
    "model": "Model", "name": "Rule", "events": "Events", "dates": "Dates",
    "upside_expansion_%": "Up %", "downside_expansion_%": "Down %",
    "no_expansion_%": "None %", "failed_upside_%": "Failed up %",
    "failed_downside_%": "Failed down %", "median_return_%": "Median ret %",
    "mean_return_%": "Mean ret %", "median_mfe_%": "MFE %", "median_mae_%": "MAE %",
    "median_bars_to_break": "Bars to break", "excess_%": "Excess %",
    "excess_low": "95% low", "excess_high": "95% high", "p": "p",
}


def _markdown(frame: pd.DataFrame, columns: dict[str, str] | None = None) -> str:
    if frame.empty:
        return "_No rows._"
    if columns:
        frame = frame.reindex(columns=list(columns)).rename(columns=columns)

    def cell(value) -> str:
        if value is None or pd.isna(value):
            return "–"
        if isinstance(value, float):
            return f"{value:,.0f}" if value.is_integer() and abs(value) >= 10 else f"{value:.3g}" \
                if abs(value) < 0.1 else f"{value:,.2f}"
        return str(value).replace("|", "\\|")

    lines = ["| " + " | ".join(frame.columns) + " |", "|" + "---|" * len(frame.columns)]
    lines += ["| " + " | ".join(map(cell, row)) + " |" for row in frame.itertuples(index=False)]
    return "\n".join(lines)


def _section(result: StudyResult) -> list[str]:
    info, tables = result.info, result.tables
    text = [
        f"## {LABEL[result.timeframe]}", "",
        f"**Verdict: {result.verdict['status']}.** {result.verdict['reason']}", "",
    ]
    for check, passed in result.verdict.get("checks", {}).items():
        text.append(f"- {'Passed' if passed else 'Not passed'}: {check}")
    text += ["", f"{info['symbols']:,} symbols, {info['bars']} completed bars, "
             f"{info['first']} to {info['last']}. Outcomes are measured over {info['horizon']} bars.",
             f"On average {info.get('eligible_stocks_per_date', 0):,.0f} stocks a date pass the "
             "data and liquidity checks.", ""]
    if info.get("windows_skipped"):
        text += [f"Windows skipped for lack of data: {info['windows_skipped']}.", ""]
    if not tables:
        return text
    for name, (begin, end) in info["parts"].items():
        text.append(f"- {name.capitalize()}: {begin} to {end}")

    models, contrasts = tables["models"], tables["contrasts"]
    rules = {"starting values": info["starting"], "chosen": info["chosen"]}
    part = "test" if info["parts"] else "all"
    for rule, params in rules.items():
        if not params:
            continue
        text += [
            "", f"### Models, {rule}: window {params['window']}, volume < {params['volume']}, "
            f"true range < {params['price']} ({'test period' if part == 'test' else 'whole year'})", "",
            _markdown(models.query("rule == @rule and part == @part"), MODEL_COLUMNS), "",
            "Differences in excess return, percentage points:", "",
            _markdown(contrasts.query("rule == @rule and part == @part")
                      .drop(columns=["rule", "part"])),
        ]
    final = "chosen" if info["chosen"] else "starting values"
    regimes, horizons = (
        tables[name][tables[name]["rule"] == final] for name in ("regimes", "horizons")
    )
    if "selection" in tables:
        text += ["", "### Threshold selection (training shortlist, chosen on validation)", "",
                 _markdown(tables["selection"])]
    if not tables.get("walk_forward", pd.DataFrame()).empty:
        walk = info["walk_forward"]
        text += ["", "### Monthly walk-forward", "", _markdown(tables["walk_forward"]), "",
                 f"Pooled excess {walk['mean']:.2f}% (95% interval {walk['low']:.2f} to {walk['high']:.2f})."]
    lead = next(c for c in tables["features"] if c.endswith("_ic"))
    ranked = tables["features"].reindex(
        tables["features"][lead].abs().sort_values(ascending=False).index)
    top = ranked.drop_duplicates("feature").groupby("group", sort=False).head(4)
    top = top.sort_values("group", kind="stable")
    text += [
        "", "### Strongest single measurements", "",
        "Rank correlation (IC) with excess return: the four strongest per group in the first period, "
        "at each one's best window. `q` corrects for the "
        "number of measurements tried; below 0.05 is notable. `volatility_ic` is the link with "
        "later movement in either direction.", "", _markdown(top),
    ]
    if "scores" in tables:
        text += ["", "### Composite score on test data", "", _markdown(tables["scores"])]
    short = {k: v for k, v in MODEL_COLUMNS.items() if k not in ("name", "dates")}
    text += [
        "", "### Market conditions (whole year, descriptive)", "",
        _markdown(regimes, {"regime": "Regime", **short}),
        "", "### Horizons (whole year, descriptive)", "",
        _markdown(horizons, {"horizon": "Bars", **short}),
    ]
    return text


def write_report(
    results: list[StudyResult], config: ResearchConfig, folder: Path, timings: dict
) -> Path:
    """Save all tables and one readable report. Returns the report path."""
    folder.mkdir(parents=True, exist_ok=True)
    text = [
        f"# Volume and price contraction, NSE equities {config.year}", "",
        f"Generated {datetime.now():%Y-%m-%d %H:%M}. Research output, not investment advice.", "",
        "**Excess %** is return above the average eligible stock on the same dates, before costs. "
        "**Up / Down %** need a close outside the range, a move of one normal true range beyond it, "
        "and a finish still outside. A narrow range is easier to leave in both directions, so "
        "compare Up with Down, not Up with other models.", "",
        "The verdict rests only on C against the average stock, A and B. The other variants are "
        "secondary: with this many rows, about one in twenty will show p < 0.05 by chance.", "",
    ]
    for result in results:
        text += [*_section(result), ""]
        for name, table in result.tables.items():
            table.to_csv(folder / f"{result.timeframe}_{name}.csv", index=False)
    text += [
        "## Limits of a one-year study", "",
        "- One year is one market. The test period holds only a few independent holding periods, "
        "so intervals are wide and may still be too narrow.",
        "- Windows start once enough 2026 bars exist; nothing from 2025 is used, even for warm-up.",
        "- Stocks missing from the symbol table (delisted earlier) cannot be included.",
        "- Entry is assumed at the signal bar's close. Costs and slippage are ignored.",
        "", "## Run time", "", *[f"- {k}: {v:.1f} s" for k, v in timings.items()], "",
    ]
    path = folder / "REPORT.md"
    path.write_text("\n".join(text), encoding="utf-8")
    summary = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "config": {k: v for k, v in asdict(config).items()},
        "timings": timings,
        "results": {r.timeframe: {"info": r.info, "verdict": r.verdict} for r in results},
    }
    (folder / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    return path
