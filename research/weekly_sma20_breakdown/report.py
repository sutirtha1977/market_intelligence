"""Write the study to Markdown, CSV and JSON."""

import json
from pathlib import Path

import pandas as pd

from research.weekly_sma20_breakdown.study import CATEGORIES, HORIZONS

SIGNAL_COLUMNS = [
    "symbol", "date", "open", "high", "low", "close", "volume", "sma_20", "previous_close",
    "previous_sma_20", "change_pct", "weeks_since_previous_signal",
    *[f"close_{k}w" for k in HORIZONS], *[f"class_{k}w" for k in HORIZONS],
]


def text_table(rows: list[list], header: list[str]) -> str:
    """A Markdown table with right-aligned numbers."""
    lines = ["| " + " | ".join(header) + " |", "|---|" + "---:|" * (len(header) - 1)]
    return "\n".join(lines + ["| " + " | ".join(map(str, row)) + " |" for row in rows])


def main_table(summary: pd.DataFrame) -> str:
    """Every horizon with counts and margins."""
    rows = []
    for r in summary.to_dict("records"):
        cells = [
            f"{r[f'{c}_%']:.1f}% ±{r[f'{c}_margin']:.1f} ({r[f'{c}_count']:,})"
            for c in map(str.lower, CATEGORIES)
        ] if r["valid"] else ["–"] * 3
        rows.append([f"{r['weeks']} week{'s' * (r['weeks'] > 1)}", f"{r['valid']:,}",
                     f"{r['signals'] - r['valid']:,}", *cells, f"{r['median_change_%']:.2f}%"])
    return text_table(rows, ["Horizon", "Valid", "Unavailable", "Within range", "Below range",
                         "Above range", "Median change"])


def compact_table(groups: dict[str, pd.DataFrame]) -> str:
    """Percentages for several sets at 1, 3 and 5 weeks."""
    rows = []
    for name, summary in groups.items():
        for r in summary[summary["weeks"].isin((1, 3, 5))].to_dict("records"):
            rows.append([name, r["weeks"], f"{r['valid']:,}",
                         *(f"{r[f'{c.lower()}_%']:.1f}%" for c in CATEGORIES)])
    return text_table(rows, ["Set", "Weeks", "Valid", *CATEGORIES])


def write_report(folder: Path, results: dict[str, dict], quality: dict[str, dict], symbols: int) -> Path:
    """Save one report plus CSV files per weekly source."""
    folder.mkdir(parents=True, exist_ok=True)
    text = [
        "# Weekly closes after a break below the weekly SMA 20", "",
        f"NSE stocks flagged `is_future` ({symbols}). Historical statistics, not a forecast.", "",
        "± is a 95% margin that treats each calendar quarter as one observation. "
        "Median change is from the signal week's close.", "",
    ]
    for source, result in results.items():
        tag = source.split()[0].lower()
        text += [f"## {source}", "", main_table(result["summary"]), "", "### Signals", ""]
        text += [f"- {k}: {v:,}" for k, v in result["counts"].items()]
        text += [
            f"- Signals within five weeks of the same stock's previous one: {result['repeat_signals']:,}",
            "", "### Data", "", *[f"- {k}: {v:,}" if isinstance(v, int) else f"- {k}: {v}"
                                 for k, v in quality[source].items()],
            "", "### Do the choices matter?", "", compact_table(result["robustness"]),
            "", "### Ordinary weeks, classified the same way", "", compact_table(result["comparisons"]),
            "", "### By period", "", compact_table(result["periods"]), "",
        ]
        signals = result["signals"].reindex(columns=SIGNAL_COLUMNS).rename(columns={"date": "week_start"})
        signals.to_csv(folder / f"{tag}_signals.csv", index=False, date_format="%Y-%m-%d",
                       float_format="%.4f")
        result["summary"].to_csv(folder / f"{tag}_summary.csv", index=False)
        result["symbols"].to_csv(folder / f"{tag}_by_symbol.csv", index=False)
    path = folder / "REPORT.md"
    path.write_text("\n".join(text), encoding="utf-8")
    (folder / "summary.json").write_text(json.dumps({
        source: {"counts": r["counts"], "quality": quality[source],
                 "summary": r["summary"].to_dict("records")}
        for source, r in results.items()
    }, indent=2, default=str), encoding="utf-8")
    return path
