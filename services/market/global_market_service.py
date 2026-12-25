"""Latest figures for every symbol in one market or index universe."""

import pandas as pd

from config.db_config import COMMODITY, CRYPTO, FOREX, GLOBAL_INDEX, NSE_INDEX, asset_tables
from database.query import fetch_frame

MARKETS = {
    "Global indices": GLOBAL_INDEX,
    "Commodities": COMMODITY,
    "Forex": FOREX,
    "Crypto": CRYPTO,
}

# Return column -> label.
PERIODS = {"chg_1d": "1D", "chg_1w": "1W", "chg_1m": "1M", "chg_ytd": "YTD"}

# A symbol this many days behind its market's newest bar is left out of rankings.
STALE_DAYS = 7

_COMMODITY_GROUPS = {
    "Energy": ("CL=F", "BZ=F", "NG=F", "HO=F", "RB=F"),
    "Metals": ("GC=F", "SI=F", "HG=F", "PL=F", "PA=F"),
    "Agriculture": ("ZC=F", "ZW=F", "ZS=F", "ZL=F", "ZM=F", "ZR=F", "KC=F", "SB=F", "CT=F", "CC=F"),
}
_FOREX_MAJORS = ("EURUSD=X", "GBPUSD=X", "USDJPY=X", "USDCHF=X", "AUDUSD=X", "USDCAD=X", "NZDUSD=X")

_NUMBERS = ["close", *PERIODS, "from_high", "rsi_14", "sma_50", "sma_200"]


def group_of(asset_key: str, symbol: str, exchange: str | None) -> str:
    """Group used to filter a market's table ("" when the market has none)."""
    if asset_key == GLOBAL_INDEX:
        return exchange or "Other"  # the exchange column holds the country
    if asset_key == COMMODITY:
        return next((name for name, members in _COMMODITY_GROUPS.items() if symbol in members), "Other")
    if asset_key == FOREX:
        if "INR" in symbol:
            return "INR pairs"
        return "Majors" if symbol in _FOREX_MAJORS else "Other"
    if asset_key == NSE_INDEX:
        return exchange or "Other"  # broad market, sectoral or derivative
    return ""


def get_market_table(asset_key: str) -> pd.DataFrame:
    """One row per active symbol that has daily prices.

    Changes are percentages of raw closes. 1W and 1M compare with the last bar
    on or before that calendar date, so markets that trade on weekends and
    markets that do not are measured over the same span. A figure without
    enough history is NaN.
    """
    tables = asset_tables(asset_key)

    def close_before(condition: str) -> str:
        return f"""
            LEFT JOIN LATERAL (
                SELECT close FROM {tables["price"]}
                WHERE symbol_id = s.symbol_id AND timeframe = '1d' AND close > 0
                  AND {condition}
                ORDER BY date DESC
                LIMIT 1
            )"""

    frame = fetch_frame(
        f"""
        SELECT s.symbol_id, s.symbol, s.name, s.exchange, bar.date, bar.close,
               (bar.close / day.close - 1) * 100 AS chg_1d,
               (bar.close / week.close - 1) * 100 AS chg_1w,
               (bar.close / month.close - 1) * 100 AS chg_1m,
               (bar.close / year.close - 1) * 100 AS chg_ytd,
               (bar.close / NULLIF(range.high, 0) - 1) * 100 AS from_high,
               NULLIF(i.rsi_14, 0) AS rsi_14,
               NULLIF(i.sma_50, 0) AS sma_50,
               NULLIF(i.sma_200, 0) AS sma_200
        FROM {tables["symbol"]} s
        CROSS JOIN LATERAL (
            SELECT date, close FROM {tables["price"]}
            WHERE symbol_id = s.symbol_id AND timeframe = '1d' AND close > 0
            ORDER BY date DESC
            LIMIT 1
        ) bar
        {close_before("date < bar.date")} day ON TRUE
        {close_before("date <= bar.date - 7")} week ON TRUE
        {close_before("date <= (bar.date - INTERVAL '1 month')::date")} month ON TRUE
        {close_before("date < date_trunc('year', bar.date)::date")} year ON TRUE
        LEFT JOIN LATERAL (
            SELECT MAX(high) AS high FROM {tables["price"]}
            WHERE symbol_id = s.symbol_id AND timeframe = '1d' AND date > bar.date - 365
        ) range ON TRUE
        LEFT JOIN {tables["indicator"]} i
            ON i.symbol_id = s.symbol_id AND i.timeframe = '1d' AND i.date = bar.date
        WHERE s.is_active = TRUE
        ORDER BY s.symbol_id
        """
    )
    frame[_NUMBERS] = frame[_NUMBERS].apply(pd.to_numeric).astype(float)
    frame["date"] = pd.to_datetime(frame["date"])
    frame["group"] = [
        group_of(asset_key, symbol, exchange)
        for symbol, exchange in zip(frame["symbol"], frame["exchange"], strict=True)
    ]
    return frame


def current_rows(frame: pd.DataFrame) -> pd.DataFrame:
    """Drop symbols whose prices have fallen behind the rest of the market."""
    if frame.empty:
        return frame
    return frame[frame["date"] >= frame["date"].max() - pd.Timedelta(days=STALE_DAYS)]


def movers(frame: pd.DataFrame, period: str, count: int = 3) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(gainers, losers) over one period, each with the largest move first."""
    ranked = current_rows(frame).dropna(subset=[period])
    gainers = ranked[ranked[period] > 0].nlargest(count, period)
    losers = ranked[ranked[period] < 0].nsmallest(count, period)
    return gainers, losers
