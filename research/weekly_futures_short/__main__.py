"""Run the study: python -m research.weekly_futures_short"""

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from research.weekly_futures_short.data import INDICATORS, load_weekly, stale_indicators
from research.weekly_futures_short.study import analyse
from research.weekly_sma20_breakdown.data import drop_unfinished, quality
from research.weekly_sma20_breakdown.report import (
    SIGNAL_COLUMNS,
    compact_table,
    main_table,
    text_table,
)

RESULTS = Path(__file__).parent / "results"


def _bullets(items: dict) -> list[str]:
    return [f"- {k}: {v:,}" if isinstance(v, int) else f"- {k}: {v}" for k, v in items.items()]


def _differences(result: dict) -> str:
    rows = [
        [name, r["weeks"], *(f"{r[c]:+.1f} ±{r[f'{c}_margin']:.1f}" for c in ("Within", "Below", "Above"))]
        for name, table in result["differences"].items() for r in table.to_dict("records")
    ]
    return text_table(rows, ["Compared with", "Weeks", "Within", "Below", "Above"])


def main() -> None:
    """Load, analyse and write the report."""
    bars = drop_unfinished(load_weekly(), datetime.now(ZoneInfo("Asia/Kolkata")).date())
    if bars.empty:
        raise SystemExit("No completed weekly bars for is_future stocks.")
    result, stale = analyse(bars), stale_indicators(bars)
    summary = result["summary"]
    print(f"{result['counts']['Signals used']:,} signals")
    print(summary[["weeks", "valid", "within_%", "below_%", "above_%"]]
          .to_string(index=False, float_format="%.1f"))

    RESULTS.mkdir(parents=True, exist_ok=True)
    text = [
        "# Weekly closes after the seven Futures short conditions", "",
        "Close below SMA 20, 50 **and 200**, with RSI 9 turning down. Historical statistics, not a "
        "forecast. ± is a 95% margin that treats each calendar quarter as one observation.", "",
        main_table(summary), "", "## Signals", "", *_bullets(result["counts"]), "",
        "Weeks left after adding each condition in turn:", "", *_bullets(result["funnel"]), "",
        "## Against other signals", "", compact_table(result["sets"]), "",
        "Difference in percentage points (this signal minus the other):", "", _differences(result), "",
        "## By period", "", compact_table(result["periods"]), "",
        "## Do the choices matter?", "", compact_table(result["robustness"]), "",
        "## Data", "", *_bullets(quality(bars)),
        *_bullets({f"Stored {k} values that differ from a recalculation": v for k, v in stale.items()}), "",
    ]
    (RESULTS / "REPORT.md").write_text("\n".join(text), encoding="utf-8")
    columns = [
        *SIGNAL_COLUMNS[:7], *INDICATORS, "previous_close", "previous_rsi_9",
        "previous_wma_rsi_9_21", *SIGNAL_COLUMNS[10:],
    ]
    result["signals"].reindex(columns=columns).rename(columns={"date": "week_start"}).to_csv(
        RESULTS / "signals.csv", index=False, date_format="%Y-%m-%d", float_format="%.4f")
    summary.to_csv(RESULTS / "summary.csv", index=False)
    result["symbols"].to_csv(RESULTS / "by_symbol.csv", index=False)
    (RESULTS / "summary.json").write_text(json.dumps(
        {"counts": result["counts"], "funnel": result["funnel"], "summary": summary.to_dict("records")},
        indent=2), encoding="utf-8")
    print(f"Report: {RESULTS / 'REPORT.md'}")


if __name__ == "__main__":
    main()
