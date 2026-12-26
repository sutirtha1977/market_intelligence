"""Forward-looking measurement. This is the only module that reads later bars."""

import numpy as np
import pandas as pd

HORIZONS = (1, 2, 3, 4)


def add_outcomes(bars: pd.DataFrame, sessions: pd.DatetimeIndex) -> pd.DataFrame:
    """For each eligible stock-day, compare the close n sessions later with its close.

    status_n: "ok", "not_yet" (the session has not happened in the data) or
    "no_bar" (the stock did not trade that session). up_n and ret_n are NaN
    unless the status is "ok". Also measures entry at the next session's open.
    """
    traded = bars[(bars["close"] > 0) & (bars["volume"] > 0)]
    closes = traded[["symbol_id", "session", "close"]]
    out = bars[bars["eligible"]].copy()

    next_open = traded[["symbol_id", "session", "open"]].rename(columns={"open": "next_open"})
    next_open["session"] -= 1
    out = out.merge(next_open, on=["symbol_id", "session"], how="left", validate="one_to_one")
    out["next_open"] = out["next_open"].where(out["next_open"] > 0)

    last = len(sessions) - 1
    for n in HORIZONS:
        later = closes.rename(columns={"close": f"close_t{n}"}).copy()
        later["session"] -= n
        out = out.merge(later, on=["symbol_id", "session"], how="left", validate="one_to_one")
        future = out[f"close_t{n}"]
        out[f"status_{n}"] = np.where(
            out["session"] + n > last, "not_yet", np.where(future.isna(), "no_bar", "ok")
        )
        out[f"up_{n}"] = np.where(future.isna(), np.nan, (future > out["close"]).astype(float))
        out[f"flat_{n}"] = np.where(future.isna(), np.nan, (future == out["close"]).astype(float))
        out[f"ret_{n}"] = (future / out["close"] - 1) * 100
        usable = future.notna() & out["next_open"].notna()
        out[f"open_up_{n}"] = np.where(usable, (future > out["next_open"]).astype(float), np.nan)
        out[f"open_ret_{n}"] = (future / out["next_open"] - 1) * 100

    # A suspicious jump anywhere from 19 bars before the signal to 4 after it.
    ordered = bars.sort_values(["symbol_id", "session"])
    flags = ordered.groupby("symbol_id", sort=False)["price_break"]
    near = flags.transform(lambda s: s.astype(int).rolling(20, min_periods=1).max())
    for n in HORIZONS:
        near = np.maximum(near, flags.shift(-n).fillna(False).astype(int))
    marked = ordered[["symbol_id", "session"]].assign(near_break=near.astype(bool))
    return out.merge(marked, on=["symbol_id", "session"], how="left", validate="one_to_one")
