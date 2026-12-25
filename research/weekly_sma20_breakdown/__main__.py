"""Run the study: python -m research.weekly_sma20_breakdown"""

import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from research.weekly_sma20_breakdown import data
from research.weekly_sma20_breakdown.report import write_report
from research.weekly_sma20_breakdown.study import analyse


def main() -> None:
    """Load, analyse both weekly sources and write the report."""
    begin = time.perf_counter()
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    symbols = data.count_futures_symbols()
    if not symbols:
        raise SystemExit("No stock is flagged is_future. Refresh the NSE futures list first.")
    sources = {
        "Stored weekly bars and SMA 20": data.load_stored_weekly(),
        "Rebuilt weeks, Monday to Friday, from daily prices": data.weekly_from_daily(data.load_daily()),
    }
    print(f"Loaded {symbols} futures stocks in {time.perf_counter() - begin:.1f} s")
    results, quality = {}, {}
    for name, bars in sources.items():
        bars = data.drop_unfinished(bars, today)
        if bars.empty:
            raise SystemExit(f"{name}: no completed bars found.")
        quality[name], results[name] = data.quality(bars), analyse(bars)
        print(f"\n{name}: {results[name]['counts']['Signals used']:,} signals")
        print(results[name]["summary"][["weeks", "valid", "within_%", "below_%", "above_%"]]
              .to_string(index=False, float_format="%.1f"))
    path = write_report(Path(__file__).parent / "results", results, quality, symbols)
    print(f"\nReport: {path}\nTotal time {time.perf_counter() - begin:.1f} s")


if __name__ == "__main__":
    main()
