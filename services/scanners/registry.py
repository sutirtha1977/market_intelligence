"""Catalogue of scanners and strategies: what they run and the rules they apply.

`rules` describe the conditions the data and logic engines implement today.
Update them in the same change as the engine.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import pandas as pd

from services.scanners.common.scanner_runner import missing_indicators
from services.scanners.future_short.future_short_entry_engine import (
    future_short_entry_engine,
)
from services.scanners.momentum_long.momentum_long_entry_engine import (
    momentum_long_entry_engine,
)
from services.scanners.weekly_long.weekly_long_entry_engine import (
    weekly_long_entry_engine,
)
from services.strategy.scanner_strategyI import strategy_data_engine
from services.strategy.scanner_strategyI.strategy_entry_engine import (
    strategy_entry_engine,
)


@dataclass(frozen=True)
class ScanDefinition:
    """One runnable scan. `name` is the stored scanner_name."""

    name: str
    title: str
    side: Literal["Long", "Short"]
    description: str
    run: Callable[..., pd.DataFrame]
    rules: tuple[str, ...]
    india_only: bool = False
    required_indicators: tuple[str, ...] = ()

    @property
    def unavailable_reason(self) -> str:
        """Why the scan cannot run, or an empty string."""
        absent = missing_indicators(self.required_indicators)
        return (
            f"It needs indicator columns that are not stored: {', '.join(absent)}."
            if absent else ""
        )


SCANNERS = (
    ScanDefinition(
        name="weekly_long",
        title="Weekly long",
        side="Long",
        description="Pullback in a weekly uptrend that turns back up on improving momentum.",
        run=weekly_long_entry_engine,
        rules=(
            "Weekly close at or above SMA 20, and above SMA 50, 100 and 200",
            "Weekly low at or below the lowest low of the previous 4 weeks",
            "SMA 20 above its value 2 weeks ago",
            "Weekly close at or above the previous week's close",
            "RSI 3 > RSI 9 > EMA 3 of RSI 9 > WMA 21 of RSI 9",
            "RSI 3 above 50",
            "OBV above its moving average",
            "Weekly price change below 10%",
            "India equity: weekly close at least ₹100",
        ),
        india_only=True,
    ),
    ScanDefinition(
        name="momentum_long",
        title="Momentum long",
        side="Long",
        description="Weekly RSI crossing up through its average while price holds above every trend line.",
        run=momentum_long_entry_engine,
        rules=(
            "Weekly close at or above SMA 20, and above SMA 50, 100 and 200",
            "RSI 9 crossed above WMA 21 of RSI 9 this week",
            "WMA 21 of RSI 9 between 30 and 50",
            "OBV above its moving average",
            "Weekly price change below 10%",
            "India equity: weekly close at least ₹100",
        ),
    ),
    ScanDefinition(
        name="future_short",
        title="Futures short",
        side="Short",
        description="Futures symbols losing short-term support as weekly RSI turns down.",
        run=future_short_entry_engine,
        rules=(
            "Symbol has listed futures",
            "Weekly close below SMA 20 and SMA 50, but above SMA 200",
            "RSI 9 crossed below WMA 21 of RSI 9 this week",
            "RSI 9 below EMA 3 of RSI 9",
            "WMA 21 of RSI 9 falling",
        ),
    ),
)

STRATEGIES = (
    ScanDefinition(
        name="strategy",
        title="Strategy I",
        side="Long",
        description="Daily breakout above the upper Bollinger Band with rising volume and delivery.",
        run=strategy_entry_engine,
        rules=(
            "Daily close above the upper Bollinger Band",
            "Volume above the previous day's",
            "Delivery % above the previous day's",
            "Delivery quantity above the previous day's",
            "Close above the previous day's close",
            "Close above ₹100",
            "Close above SMA 20, 50, 100 and 200",
            "Daily price change below 10%",
        ),
        india_only=True,
        required_indicators=strategy_data_engine.REQUIRED_INDICATORS,
    ),
)

_TITLES = {scan.name: scan.title for scan in (*SCANNERS, *STRATEGIES)}


def scanner_title(name: str) -> str:
    """Display title for a stored scanner_name."""
    return _TITLES.get(name, name.replace("_", " ").capitalize())
