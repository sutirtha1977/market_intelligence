"""Flag the Futures short conditions and compare them with simpler signals."""

import numpy as np
import pandas as pd

from research.weekly_sma20_breakdown.study import (
    CATEGORIES,
    HORIZONS,
    add_context,
    add_outcomes,
    comparisons,
    robustness,
    select_signals,
    summarize,
)

MAIN = "All seven conditions (close < SMA 200)"
ABOVE = "Same, but close > SMA 200"
BREAK = "Simple weekly break below SMA 20"
STATE = "Any falling week below SMA 20, 50 and 200"
CONDITIONS = (
    "Close < SMA 20", "Close < SMA 50", "Close < SMA 200",
    "Previous RSI 9 > its WMA 21", "RSI 9 < its WMA 21", "RSI 9 < its EMA 3",
    "WMA 21 of RSI 9 falling",
)


def flag_conditions(bars: pd.DataFrame) -> pd.DataFrame:
    """One True/False column per condition, from this week and the week before.

    Averages are stored as 0 until enough history exists, so 0 means missing.
    """
    stock = bars.groupby("symbol_id", sort=False)
    previous_rsi, previous_wma = stock["rsi_9"].shift(1), stock["wma_rsi_9_21"].shift(1)
    close, rsi, wma = bars["close"], bars["rsi_9"], bars["wma_rsi_9_21"]
    momentum = (wma > 0) & (previous_wma > 0)
    return pd.DataFrame({
        "Close < SMA 20": (bars["sma_20"] > 0) & (close < bars["sma_20"]),
        "Close < SMA 50": (bars["sma_50"] > 0) & (close < bars["sma_50"]),
        "Close < SMA 200": (bars["sma_200"] > 0) & (close < bars["sma_200"]),
        "Previous RSI 9 > its WMA 21": momentum & (previous_rsi > previous_wma),
        "RSI 9 < its WMA 21": momentum & (rsi < wma),
        "RSI 9 < its EMA 3": rsi < bars["ema_rsi_9_3"],
        "WMA 21 of RSI 9 falling": momentum & (wma < previous_wma),
    })[list(CONDITIONS)]


def difference(one: pd.DataFrame, other: pd.DataFrame) -> pd.DataFrame:
    """Share of `one` minus share of `other`, with a 95% margin by calendar quarter."""
    table = []
    for k in HORIZONS:
        row: dict[str, float] = {"weeks": k}
        for name in CATEGORIES:
            total, parts = 0.0, []
            for sign, rows in ((1, one), (-1, other)):
                seen = rows[rows[f"class_{k}w"].notna()]
                hit = (seen[f"class_{k}w"] == name).astype(float)
                total += sign * hit.mean()
                quarter = seen["date"].dt.to_period("Q")
                parts.append(sign * (hit - hit.mean()).groupby(quarter).sum() / len(seen))
            error = parts[0].add(parts[1], fill_value=0)
            spread = np.sqrt((error**2).sum() * len(error) / max(len(error) - 1, 1))
            row[name] = total * 100
            row[f"{name}_margin"] = 196 * spread
        table.append(row)
    return pd.DataFrame(table)


def analyse(bars: pd.DataFrame) -> dict:
    """Run the study on stored weekly bars."""
    full = add_outcomes(add_context(bars))
    flags = flag_conditions(full)
    plain_break = full["breakdown"]
    others = flags.drop(columns="Close < SMA 200").all(axis=1)

    remaining, funnel = pd.Series(True, index=full.index), {"Completed weekly bars": len(full)}
    for name in CONDITIONS:
        remaining &= flags[name]
        funnel[name] = int(remaining.sum())

    def pick(mask: pd.Series, label: str) -> tuple[pd.DataFrame, dict[str, int]]:
        return select_signals(full.assign(breakdown=mask), label)

    signals, counts = pick(flags.all(axis=1), "Weeks meeting all seven conditions")
    no_sma = int((others & ~(full["sma_200"] > 0)).sum())
    counts["Not counted: other six conditions met, but under 200 weeks of history"] = no_sma
    price = flags[["Close < SMA 20", "Close < SMA 50", "Close < SMA 200"]].all(axis=1)
    sets = {
        MAIN: signals,
        ABOVE: pick(others & (full["sma_200"] > 0) & (full["close"] > full["sma_200"]), ABOVE)[0],
        BREAK: pick(plain_break, BREAK)[0],
        STATE: pick(price & (full["change_pct"] < 0) & ~flags.all(axis=1), STATE)[0],
    }
    period = (signals["date"].dt.year // 5 * 5).astype(int)
    by_symbol = [summarize(r).assign(symbol=s) for s, r in signals.groupby("symbol")]
    return {
        "signals": signals.join(
            full.groupby("symbol_id")[["rsi_9", "wma_rsi_9_21"]].shift(1).add_prefix("previous_")),
        "counts": counts,
        "funnel": funnel,
        "summary": summarize(signals, intervals=True),
        "sets": {k: summarize(v) for k, v in sets.items()}
        | {"Every week": summarize(comparisons(full)["Every week"])},
        "differences": {k: difference(signals, v) for k, v in sets.items() if k != MAIN and len(signals)},
        "robustness": {k: summarize(v) for k, v in robustness(signals).items()},
        "periods": {f"{y}-{y + 4}": summarize(r) for y, r in signals.groupby(period)},
        "symbols": pd.concat(by_symbol, ignore_index=True) if by_symbol else pd.DataFrame(),
    }
