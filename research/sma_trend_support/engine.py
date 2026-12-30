"""Vectorised trend, touch, bounce and breakdown detection.

Arrays are (bars, columns), one column per stock or shuffled copy, aligned so the
last bar is in the last row and shorter histories start with NaN.
"""

import numpy as np

PERIODS = (10, 20, 30, 40, 50, 75, 100, 120, 150)
ATR_BARS = 14
ARM, NEAR, BREAK = 1.5, 0.25, 0.5


def sma(close: np.ndarray, n: int) -> np.ndarray:
    """Simple moving average that ignores the leading NaN padding."""
    filled = np.nan_to_num(close)
    total = np.cumsum(filled, axis=0)
    count = np.cumsum(~np.isnan(close), axis=0)
    out = np.full_like(close, np.nan)
    out[n:] = (total[n:] - total[:-n]) / n
    if len(close) >= n:
        out[n - 1] = total[n - 1] / n
    out[count < n] = np.nan
    return out


def atr(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> np.ndarray:
    """Average true range in price units, averaged as a percentage of price."""
    prev = np.vstack([np.full((1, close.shape[1]), np.nan), close[:-1]])
    true_range = np.maximum(high, prev) - np.minimum(low, prev)
    return sma(true_range / prev, ATR_BARS) * close


def lagged(line: np.ndarray, n: int) -> np.ndarray:
    lag = max(1, n // 10)
    return np.vstack([np.full((lag, line.shape[1]), np.nan), line[:-lag]])


def scan(high, low, close, line, slope_ref, width, record=False):
    """Run the state machine. `width` is the ATR.

    Returns a list of (touch bars, columns, outcome bars, bounced) arrays, plus trend
    records and the final state when `record` is true.
    """
    bars, cols = close.shape
    on = np.zeros(cols, bool)
    established = np.zeros(cols, bool)
    armed = np.zeros(cols, bool)
    touching = np.zeros(cols, bool)
    start = np.zeros(cols, int)
    touch_bar = np.zeros(cols, int)
    events, trends = [], []
    valid = np.isfinite(line) & np.isfinite(slope_ref) & np.isfinite(width)
    above = close > line
    broken = valid & (close < line - BREAK * width)
    far = valid & (close >= line + ARM * width)
    near = valid & (low <= line + NEAR * width)
    begin = valid & above & (line > slope_ref)
    for t in range(bars):
        if not valid[t].any():
            continue
        was_touching = touching.copy()
        # Breakdown ends the trend; if no touch was open, this bar is touch and failure at once.
        fell = on & broken[t]
        counted = np.flatnonzero(fell & established)
        if counted.size:
            touched = np.where(touching[counted], touch_bar[counted], t)
            events.append((touched, counted, np.full(counted.size, t), np.zeros(counted.size, bool)))
            if record:
                trends.extend(zip(counted, start[counted], np.full(counted.size, t), strict=True))
        on &= ~fell
        established &= ~fell
        armed &= ~fell
        touching &= ~fell
        # Bounce, only on a bar after the touch.
        rose = was_touching & on & far[t]
        hit = np.flatnonzero(rose)
        if hit.size:
            events.append((touch_bar[hit].copy(), hit, np.full(hit.size, t), np.ones(hit.size, bool)))
        touching &= ~rose
        # New touch of an armed trend. A bounce bar re-arms for later bars only.
        new = armed & on & near[t]
        touching |= new
        touch_bar[new] = t
        armed &= ~new
        reach = on & ~touching & far[t]
        armed |= reach
        established |= reach
        fresh = ~on & ~fell & begin[t]
        on |= fresh
        start[fresh] = t
        reach = fresh & far[t]
        armed |= reach
        established |= reach
    if events:
        out = [np.concatenate(part) for part in zip(*events, strict=True)]
    else:
        out = [np.zeros(0, int), np.zeros(0, int), np.zeros(0, int), np.zeros(0, bool)]
    if record:
        state = {"on": on & established, "touching": touching, "armed": armed, "start": start}
        return out, trends, state
    return out


def detect(high, low, close, n, shift=0.0, record=False):
    """Detect events for one SMA period, optionally on a line shifted by `shift` ATR."""
    line, width = sma(close, n), atr(high, low, close)
    ref = lagged(line, n)
    return scan(high, low, close, line + shift * width, ref + shift * width, width, record)


def shuffle_bars(high, low, close, era, block, copies, rng):
    """Return shuffled copies: blocks of whole bars permuted within each stock and era.

    `era` is an integer array shaped like `close`; column c of the result set k is
    stock c, copy k, laid out as copies x stocks.
    """
    bars, cols = close.shape
    log_close = np.log(close)
    step = np.diff(log_close, axis=0, prepend=np.nan)
    up, down = np.log(high) - log_close, np.log(low) - log_close
    steps = np.full((bars, cols * copies), np.nan)
    ups, downs = steps.copy(), steps.copy()
    for c in range(cols):
        real = np.flatnonzero(np.isfinite(step[:, c]))
        if not real.size:
            continue
        groups = [real[era[real, c] == e] for e in np.unique(era[real, c])]
        for k in range(copies):
            order = []
            for rows in groups:
                offset = rng.integers(block)
                pieces = np.split(rows, np.arange(offset, len(rows), block))
                order.extend(pieces[i] for i in rng.permutation(len(pieces)))
            order = np.concatenate(order)
            column = k * cols + c
            steps[real, column] = step[order, c]
            ups[real, column] = up[order, c]
            downs[real, column] = down[order, c]
    price = np.exp(np.nancumsum(steps, axis=0))
    price[np.isnan(steps)] = np.nan
    return price * np.exp(ups), price * np.exp(downs), price
