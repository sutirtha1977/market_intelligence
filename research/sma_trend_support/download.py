"""Download NIFTY 200 history from Yahoo Finance (daily, weekly, monthly)."""

import time
from pathlib import Path

import pandas as pd
import yfinance as yf

HERE = Path(__file__).parent
DATA = HERE / "data"
INTERVALS = ("1d", "1wk", "1mo")


def fetch(symbol: str, interval: str) -> pd.DataFrame:
    """Return one symbol's full history, retrying a few times. Empty if Yahoo has none."""
    for attempt in range(4):
        try:
            frame = yf.Ticker(f"{symbol}.NS").history(
                period="max", interval=interval, auto_adjust=False, actions=True
            )
            if len(frame):
                return frame
        except Exception as error:
            print(symbol, interval, type(error).__name__, error, flush=True)
        time.sleep(3 * (attempt + 1))
    return pd.DataFrame()


def fetch_index() -> None:
    """Save the NIFTY 50 index and a NIFTY 50 fund, used as comparisons."""
    frames = []
    for ticker in ("^NSEI", "NIFTYBEES.NS"):
        frame = yf.Ticker(ticker).history(period="max", auto_adjust=False).reset_index()
        frame["Date"] = frame["Date"].dt.tz_localize(None).dt.normalize()
        frame["symbol"] = ticker
        frames.append(frame)
    out = pd.concat(frames, ignore_index=True)
    out.columns = [c.lower().replace(" ", "_") for c in out.columns]
    out.to_parquet(DATA / "index.parquet")


def main() -> None:
    fetch_index()
    members = pd.read_csv(DATA / "nifty200_members.csv")
    for interval in INTERVALS:
        frames, missing = [], []
        for symbol in members["Symbol"]:
            frame = fetch(symbol, interval)
            if frame.empty:
                missing.append(symbol)
                continue
            frame = frame.reset_index().rename(columns={"index": "Date", "Datetime": "Date"})
            frame["Date"] = pd.to_datetime(frame["Date"]).dt.tz_localize(None).dt.normalize()
            frame["symbol"] = symbol
            frames.append(frame)
            time.sleep(0.25)
        out = pd.concat(frames, ignore_index=True)
        out.columns = [c.lower().replace(" ", "_") for c in out.columns]
        out.to_parquet(DATA / f"yahoo_{interval}.parquet")
        print(
            interval,
            out["symbol"].nunique(),
            "symbols",
            len(out),
            "rows",
            out["date"].min().date(),
            out["date"].max().date(),
            "missing:",
            missing,
            flush=True,
        )


if __name__ == "__main__":
    main()
