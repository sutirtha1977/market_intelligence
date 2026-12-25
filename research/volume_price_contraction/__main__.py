"""Command line entry point.

    python -m research.volume_price_contraction study
    python -m research.volume_price_contraction screen --date 2026-10-30
"""

import argparse
import time
from dataclasses import replace
from datetime import date, datetime
from datetime import time as clock

from research.volume_price_contraction.config import RESULTS_DIR, ResearchConfig
from research.volume_price_contraction.models import Params
from research.volume_price_contraction.panel import load_panel
from research.volume_price_contraction.report import write_report
from research.volume_price_contraction.screen import screen
from research.volume_price_contraction.study import run_study
from services.market.session_service import IST


def _study(config: ResearchConfig, timeframes: list[str]) -> None:
    timings, panels = {}, {}
    for timeframe in config.timeframes:
        begin = time.perf_counter()
        try:
            panels[timeframe] = load_panel(config, timeframe, daily=panels.get("1d"))
        except ValueError as error:
            if timeframe in timeframes:
                raise
            print(f"{timeframe}: {error}")
            continue
        timings[f"Load {timeframe}"] = time.perf_counter() - begin
        print(f"{timeframe}: {len(panels[timeframe].dates)} bars, {len(panels[timeframe].symbols)} symbols")
    results = []
    for timeframe in timeframes:
        begin = time.perf_counter()
        higher = {k: panels[k] for k in ("1wk", "1mo") if k in panels} if timeframe == "1d" else None
        result = run_study(config, panels[timeframe], higher)
        timings[f"Study {timeframe}"] = time.perf_counter() - begin
        print(f"{timeframe}: {result.verdict['status']}. {result.verdict['reason']}")
        results.append(result)
    print(f"Report: {write_report(results, config, RESULTS_DIR, timings)}")


def _screen(config: ResearchConfig, args: argparse.Namespace) -> None:
    as_of = datetime.combine(args.date, clock(23, 59), IST) if args.date else None
    panel = load_panel(config, args.timeframe, as_of)
    table = screen(panel, Params(args.window, args.volume, args.price), config)
    if table.empty:
        print(f"No stock was contracting on {panel.dates[-1]:%Y-%m-%d}.")
        return
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"screen_{args.timeframe}_{panel.dates[-1]:%Y-%m-%d}.csv"
    table.to_csv(path, index=False)
    print(table["classification"].value_counts().to_string())
    show = ["symbol", "close", "volume_ratio", "true_range_ratio", "score", "classification"]
    print(table[show].head(20).to_string(index=False, float_format="%.2f"))
    print(f"{len(table)} stocks saved to {path}. Descriptive only, not buy signals.")


def main() -> None:
    """Parse arguments and run."""
    defaults = ResearchConfig()
    window, volume, price = defaults.illustrative
    parser = argparse.ArgumentParser(prog="python -m research.volume_price_contraction")
    parser.add_argument("--include-incomplete", action="store_true", help="also use unfinished bars")
    parser.add_argument("--min-price", type=float, default=defaults.min_price)
    parser.add_argument("--min-turnover", type=float, default=defaults.min_median_turnover,
                        help="median daily turnover in rupees")
    commands = parser.add_subparsers(dest="command", required=True)
    study = commands.add_parser("study", help="run the historical validation")
    study.add_argument("--timeframes", nargs="+", choices=list(defaults.timeframes),
                       default=list(defaults.timeframes))
    one = commands.add_parser("screen", help="list contracting stocks on one date")
    one.add_argument("--date", type=date.fromisoformat, help="YYYY-MM-DD, default latest")
    one.add_argument("--timeframe", choices=list(defaults.timeframes), default="1d")
    one.add_argument("--window", type=int, default=window)
    one.add_argument("--volume", type=float, default=volume, help="maximum volume ratio")
    one.add_argument("--price", type=float, default=price, help="maximum true range ratio")
    args = parser.parse_args()
    config = replace(
        defaults, include_incomplete=args.include_incomplete,
        min_price=args.min_price, min_median_turnover=args.min_turnover,
    )
    try:
        if args.command == "study":
            _study(config, args.timeframes)
        else:
            _screen(config, args)
    except ValueError as error:  # too little data, or none stored for the date
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
