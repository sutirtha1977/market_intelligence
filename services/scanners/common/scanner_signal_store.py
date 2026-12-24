"""Persistence for the unified scanner_signals table."""

import pandas as pd

from config.logger import log
from database.connection import get_db_connection_cm
from database.equity.scanner import SIGNAL_COLUMNS, SIGNAL_KEY
from database.query import upsert_frame

VALID_SCANNER_BIASES = {"Buy", "Sell"}

_RUN_COLUMNS = ("asset_type", "scanner_name", "scanner_bias")
_TEXT_COLUMNS = {"symbol", "sector", "signal_timeframe", "signal_date"}

REQUIRED_SIGNAL_COLUMNS = [
    "symbol_id", "symbol", "signal_date", "signal_timeframe",
    "signal_open", "signal_high", "signal_low", "signal_close",
    "signal_adj_close", "signal_pct_price_change", "marketcap", "sector",
]


def normalize_bias(scanner_bias: str | None) -> str:
    """Return "Buy" or "Sell", accepting any letter case."""
    bias = str(scanner_bias).strip().capitalize()
    if bias not in VALID_SCANNER_BIASES:
        raise ValueError(
            f"Invalid scanner_bias: {scanner_bias}. Expected 'Buy' or 'Sell'."
        )
    return bias


def prepare_signals(df: pd.DataFrame) -> pd.DataFrame:
    """Coerce scanner output to table types and drop rows without a key."""
    missing = [c for c in REQUIRED_SIGNAL_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Missing scanner signal columns: {missing}")

    columns = [c for c in SIGNAL_COLUMNS if c not in _RUN_COLUMNS]
    signals = df.reindex(columns=columns).copy()
    signals["signal_date"] = pd.to_datetime(signals["signal_date"], errors="coerce")
    for column in columns:
        kind = SIGNAL_COLUMNS[column]
        if column in _TEXT_COLUMNS or "BOOLEAN" in kind:
            continue
        signals[column] = pd.to_numeric(signals[column], errors="coerce")
        if "INT" in kind:
            signals[column] = signals[column].astype("Int64")

    key = ["symbol_id", "signal_date", "signal_timeframe"]
    signals = signals.dropna(subset=[*key, "symbol"])
    signals["symbol"] = signals["symbol"].astype(str).str.strip()
    signals["sector"] = signals["sector"].fillna("").astype(str)
    return signals.drop_duplicates(key, keep="last")


def save_scanner_signals(
    df: pd.DataFrame, asset_type: str, scanner_name: str, scanner_bias: str
) -> int:
    """Insert new signals and update changed ones. Returns signals processed."""
    bias = normalize_bias(scanner_bias)
    if df is None or df.empty:
        return 0
    signals = prepare_signals(df).assign(
        asset_type=asset_type, scanner_name=scanner_name, scanner_bias=bias
    )
    with get_db_connection_cm() as conn:
        changed = upsert_frame(conn, "scanner_signals", signals, SIGNAL_KEY)
    log(
        f"Signals saved | {scanner_name} | {asset_type} | "
        f"processed={len(signals)} | changed={changed}"
    )
    return len(signals)
