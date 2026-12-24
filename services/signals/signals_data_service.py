"""Stored scanner signals joined with each symbol's latest market data."""

import pandas as pd

from config.db_config import asset_tables
from database.query import fetch_frame

LOOKBACK = "6 months"

_PRICES = ("open", "high", "low", "close")
_INDICATORS = (
    "rsi_3", "rsi_9", "ema_rsi_9_3", "wma_rsi_9_21",
    "rs", "rs_ma", "rs_slope", "rs_ma_rising", "rs_ma_falling",
    "obv", "obv_sma_13", "obv_sma_21",
)


def _latest_bar(tables: dict[str, str], alias: str, timeframe: str) -> str:
    """LATERAL join returning a symbol's newest bar through the primary key."""
    return f"""
        LEFT JOIN LATERAL (
            SELECT p.date, {", ".join(f"p.{c}" for c in _PRICES)},
                   {", ".join(f"i.{c}" for c in _INDICATORS)}
            FROM {tables["price"]} p
            LEFT JOIN {tables["indicator"]} i
                ON i.symbol_id = p.symbol_id
               AND i.timeframe = p.timeframe
               AND i.date = p.date
            WHERE p.symbol_id = symbols.symbol_id
              AND p.timeframe = '{timeframe}'
            ORDER BY p.date DESC
            LIMIT 1
        ) {alias} ON TRUE
    """


def _aliased(alias: str, prefix: str) -> str:
    return ", ".join(
        f"{alias}.{c} AS {prefix}_{c}" for c in ("date", *_PRICES, *_INDICATORS)
    )


def fetch_scanner_signals_with_latest_data(asset_type: str) -> pd.DataFrame:
    """Signals from the last six months, newest first.

    The latest daily and weekly bars are looked up once per symbol, then
    joined back, so cost depends on distinct symbols rather than signals.
    """
    tables = asset_tables(asset_type)
    return fetch_frame(
        f"""
        WITH recent AS MATERIALIZED (
            SELECT asset_type, scanner_name, scanner_bias, symbol_id, symbol,
                   signal_date, signal_timeframe, signal_open, signal_high,
                   signal_low, signal_close, signal_pct_price_change
            FROM scanner_signals
            WHERE asset_type = %(asset_type)s
              AND signal_date BETWEEN CURRENT_DATE - INTERVAL '{LOOKBACK}'
                                  AND CURRENT_DATE
        ),
        latest AS MATERIALIZED (
            SELECT symbols.symbol_id,
                   {_aliased("d", "daily")}, {_aliased("w", "weekly")}
            FROM (SELECT DISTINCT symbol_id FROM recent) symbols
            {_latest_bar(tables, "d", "1d")}
            {_latest_bar(tables, "w", "1wk")}
        )
        SELECT recent.*, {", ".join(
            f"latest.{prefix}_{c}"
            for prefix in ("daily", "weekly")
            for c in ("date", *_PRICES, *_INDICATORS)
        )}
        FROM recent
        LEFT JOIN latest USING (symbol_id)
        ORDER BY recent.signal_date DESC, recent.symbol_id
        """,
        {"asset_type": asset_type},
    )
