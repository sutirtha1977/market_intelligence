"""Read models for the NSE index pages."""

import calendar

import pandas as pd

from config.constants import FREQUENCIES
from config.db_config import ASSET_TABLE_CONFIG, NSE_INDEX, asset_tables
from database.query import fetch_frame

MONTHS = list(calendar.month_abbr)[1:]


def get_index_overview() -> pd.DataFrame:
    """Latest close, SRT range and distance-from-high inputs for each index."""
    tables = ASSET_TABLE_CONFIG[NSE_INDEX]
    frame = fetch_frame(
        f"""
        WITH latest AS (
            SELECT MAX(date) AS day FROM {tables["price"]} WHERE timeframe = '1d'
        ),
        all_time AS (
            SELECT symbol_id, MAX(high) AS ath
            FROM {tables["price"]}
            WHERE timeframe = '1d'
            GROUP BY symbol_id
        ),
        last_year AS (
            SELECT symbol_id,
                   MAX(high) AS high_52w,
                   MAX(close) FILTER (WHERE date = (SELECT day FROM latest)) AS close
            FROM {tables["price"]}
            WHERE timeframe = '1d' AND date >= (SELECT day FROM latest) - 365
            GROUP BY symbol_id
        ),
        srt_range AS (
            SELECT index_id, MIN(srt) AS min_srt, MAX(srt) AS max_srt
            FROM {tables["srt"]}
            WHERE timeframe = '1d'
            GROUP BY index_id
        )
        SELECT s.symbol_id,
               s.symbol AS "Symbol", s.exchange AS "Type",
               today.srt AS "SRT", r.min_srt AS "Min SRT", r.max_srt AS "Max SRT",
               y.close AS "Close", COALESCE(a.ath, 0) AS "ATH",
               COALESCE(y.high_52w, 0) AS "52W High",
               l.day AS "Date"
        FROM {tables["symbol"]} s
        CROSS JOIN latest l
        JOIN last_year y ON y.symbol_id = s.symbol_id AND y.close IS NOT NULL
        JOIN all_time a ON a.symbol_id = s.symbol_id
        LEFT JOIN srt_range r ON r.index_id = s.symbol_id
        LEFT JOIN {tables["srt"]} today
            ON today.index_id = s.symbol_id
           AND today.timeframe = '1d'
           AND today.date = l.day
        WHERE s.symbol <> 'India VIX'
        ORDER BY today.srt ASC
        """
    )
    if frame.empty:
        return frame
    ratios = ["SRT", "Min SRT", "Max SRT"]
    frame[ratios] = frame[ratios].apply(pd.to_numeric).round(2)
    prices = ["Close", "ATH", "52W High"]
    frame[prices] = frame[prices].apply(pd.to_numeric).round(0).astype("Int64")
    return frame


def get_index_srt_history(symbol_id: int) -> pd.DataFrame:
    """Daily SRT of one index, oldest first."""
    frame = fetch_frame(
        f"""
        SELECT date, srt
        FROM {ASSET_TABLE_CONFIG[NSE_INDEX]["srt"]}
        WHERE index_id = %s AND timeframe = '1d' AND srt IS NOT NULL
        ORDER BY date
        """,
        (int(symbol_id),),
    )
    frame["date"] = pd.to_datetime(frame["date"])
    frame["srt"] = pd.to_numeric(frame["srt"]).astype(float)
    return frame


def fetch_index_rsi_crossovers(
    range_min: float,
    range_max: float,
    asset_key: str = NSE_INDEX,
    timeframe: str = "1d",
) -> pd.DataFrame:
    """Indices whose RSI(9) crossed above WMA(RSI 9, 21) on the latest bar.

    Only crossings with `range_min < WMA < range_max` are returned. The two
    newest bars per index are read through the primary key.
    """
    tables = asset_tables(asset_key)
    if timeframe not in FREQUENCIES:
        raise ValueError(f"Unknown timeframe: {timeframe!r}")
    return fetch_frame(
        f"""
        SELECT s.name AS "Symbol", bar.date AS "Date",
               ROUND(bar.rsi_9::numeric, 2)::float8 AS "RSI_9",
               ROUND(bar.wma::numeric, 2)::float8 AS "WMA_RSI_9_21"
        FROM {tables["symbol"]} s
        CROSS JOIN LATERAL (
            SELECT date, rsi_9, wma,
                   LEAD(rsi_9) OVER newest AS prev_rsi,
                   LEAD(wma) OVER newest AS prev_wma
            FROM (
                SELECT date, rsi_9, wma_rsi_9_21 AS wma
                FROM {tables["indicator"]}
                WHERE symbol_id = s.symbol_id AND timeframe = %(timeframe)s
                ORDER BY date DESC
                LIMIT 2
            ) recent
            WINDOW newest AS (ORDER BY date DESC)
            ORDER BY date DESC
            LIMIT 1
        ) bar
        WHERE bar.rsi_9 > bar.wma
          AND bar.prev_rsi <= bar.prev_wma
          AND bar.wma > %(low)s AND bar.wma < %(high)s
        ORDER BY bar.rsi_9 DESC
        """,
        {"timeframe": timeframe, "low": range_min, "high": range_max},
    )


def get_index_monthly_returns(symbol: str, asset_key: str = NSE_INDEX) -> pd.DataFrame:
    """Monthly % returns: one row per year (ascending), columns Jan..Dec.

    Months without a bar, and the first stored month (which has no previous
    close), are NaN so they do not count as 0% returns in any statistic.
    """
    tables = asset_tables(asset_key)
    rows = fetch_frame(
        f"""
        SELECT p.date, p.close
        FROM {tables["price"]} p
        JOIN {tables["symbol"]} s ON s.symbol_id = p.symbol_id
        WHERE s.symbol = %(symbol)s AND p.timeframe = '1mo'
        ORDER BY p.date
        """,
        {"symbol": symbol},
    )
    if rows.empty:
        return pd.DataFrame(columns=MONTHS, dtype=float)

    dates = pd.to_datetime(rows["date"])
    previous = rows["close"].shift(1)
    returns = ((rows["close"] - previous) / previous.where(previous != 0) * 100).round(2)
    table = (
        pd.DataFrame({"Year": dates.dt.year, "Month": dates.dt.month, "Return": returns})
        .pivot(index="Year", columns="Month", values="Return")
        .reindex(columns=range(1, 13))
        .astype(float)
    )
    table.columns = MONTHS
    return table
