# services/chart/chart_data_service.py

"""
Chart data service for TradingView-style charting.
Fetches OHLCV price data and technical indicators from PostgreSQL.
"""

from typing import Optional, Tuple
import pandas as pd
from sqlalchemy import text
from database.connection import get_engine
from config.db_config import ASSET_TABLE_CONFIG
from config.logger import log


def get_symbol_info(symbol: str, asset_class: str) -> Optional[dict]:
    """
    Fetch symbol metadata from the symbols table.

    Args:
        symbol: Symbol ticker without exchange suffix (e.g., 'RELIANCE', 'AAPL')
        asset_class: Asset class key from ASSET_TABLE_CONFIG

    Returns:
        Dictionary with symbol_id, name, symbol, exchange, or None if not found
    """
    if asset_class not in ASSET_TABLE_CONFIG:
        log(f"❌ Invalid asset class: {asset_class}")
        return None

    config = ASSET_TABLE_CONFIG[asset_class]
    symbol_table = config.get("symbol")

    if not symbol_table:
        log(f"❌ No symbol table for asset class: {asset_class}")
        return None

    query = f"""
        SELECT symbol_id, name, symbol, exchange, series, is_active
        FROM {symbol_table}
        WHERE UPPER(TRIM(symbol)) = UPPER(TRIM(%(symbol)s))
        AND is_active = TRUE
        LIMIT 1
    """

    try:
        engine = get_engine()
        with engine.connect() as conn:
            result = conn.execute(text(query), {"symbol": symbol})
            row = result.fetchone()

            if row:
                return {
                    "symbol_id": row[0],
                    "name": row[1],
                    "symbol": row[2],
                    "exchange": row[3],
                    "series": row[4] if len(row) > 4 else None,
                    "is_active": row[5] if len(row) > 5 else True,
                    "asset_class": asset_class,
                }
            return None

    except Exception as e:
        log(f"❌ Error fetching symbol info for {symbol}: {e}")
        return None


def get_price_data(
    symbol_id: int,
    asset_class: str,
    timeframe: str = "1d",
    limit: int = 365
) -> pd.DataFrame:
    """
    Fetch OHLCV price data for a symbol.

    Args:
        symbol_id: Symbol ID from the symbols table
        asset_class: Asset class key from ASSET_TABLE_CONFIG
        timeframe: '1d', '1wk', or '1mo'
        limit: Number of recent candles to fetch

    Returns:
        DataFrame with columns: date, open, high, low, close, adj_close, volume
    """
    if asset_class not in ASSET_TABLE_CONFIG:
        log(f"❌ Invalid asset class: {asset_class}")
        return pd.DataFrame()

    config = ASSET_TABLE_CONFIG[asset_class]
    price_table = config.get("price")

    if not price_table:
        log(f"❌ No price table for asset class: {asset_class}")
        return pd.DataFrame()

    query = f"""
        SELECT
            date,
            open,
            high,
            low,
            close,
            adj_close,
            volume,
            pct_price_change
        FROM {price_table}
        WHERE symbol_id = %(symbol_id)s
        AND timeframe = %(timeframe)s
        ORDER BY date DESC
        LIMIT %(limit)s
    """

    try:
        engine = get_engine()
        df = pd.read_sql_query(
            query,
            engine,
            params={"symbol_id": symbol_id, "timeframe": timeframe, "limit": limit}
        )

        if not df.empty:
            # Sort by date ascending for plotting
            df = df.sort_values("date").reset_index(drop=True)
            df["date"] = pd.to_datetime(df["date"])

        return df

    except Exception as e:
        log(f"❌ Error fetching price data: {e}")
        return pd.DataFrame()


def get_indicator_data(
    symbol_id: int,
    asset_class: str,
    timeframe: str = "1d",
    limit: int = 365
) -> pd.DataFrame:
    """
    Fetch technical indicator data for a symbol.

    Args:
        symbol_id: Symbol ID from the symbols table
        asset_class: Asset class key from ASSET_TABLE_CONFIG
        timeframe: '1d', '1wk', or '1mo'
        limit: Number of recent data points to fetch

    Returns:
        DataFrame with indicator columns
    """
    if asset_class not in ASSET_TABLE_CONFIG:
        log(f"❌ Invalid asset class: {asset_class}")
        return pd.DataFrame()

    config = ASSET_TABLE_CONFIG[asset_class]
    indicator_table = config.get("indicator")

    if not indicator_table:
        log(f"❌ No indicator table for asset class: {asset_class}")
        return pd.DataFrame()

    query = f"""
        SELECT
            date,
            ema_3, ema_5, ema_7, ema_9, ema_10,
            sma_20, sma_50, sma_100, sma_200,
            sma_10_vol, sma_20_vol,
            rsi_3, rsi_9, rsi_14,
            ema_rsi_9_3, wma_rsi_9_21,
            bb_upper, bb_middle, bb_lower,
            obv, obv_sma_13, obv_sma_21
        FROM {indicator_table}
        WHERE symbol_id = %(symbol_id)s
        AND timeframe = %(timeframe)s
        ORDER BY date DESC
        LIMIT %(limit)s
    """

    try:
        engine = get_engine()
        df = pd.read_sql_query(
            query,
            engine,
            params={"symbol_id": symbol_id, "timeframe": timeframe, "limit": limit}
        )

        if not df.empty:
            # Sort by date ascending for plotting
            df = df.sort_values("date").reset_index(drop=True)
            df["date"] = pd.to_datetime(df["date"])

        return df

    except Exception as e:
        log(f"❌ Error fetching indicator data: {e}")
        return pd.DataFrame()


def get_chart_data(
    symbol: str,
    asset_class: str,
    timeframe: str = "1d",
    limit: int = 365
) -> Tuple[Optional[dict], pd.DataFrame, pd.DataFrame]:
    """
    Fetch complete chart data: symbol info, price data, and indicators.

    Args:
        symbol: Symbol ticker without exchange suffix
        asset_class: Asset class key from ASSET_TABLE_CONFIG
        timeframe: '1d', '1wk', or '1mo'
        limit: Number of candles to fetch

    Returns:
        Tuple of (symbol_info, price_df, indicator_df)
    """
    # Get symbol info
    symbol_info = get_symbol_info(symbol, asset_class)
    if not symbol_info:
        log(f"❌ Symbol not found: {symbol}")
        return None, pd.DataFrame(), pd.DataFrame()

    symbol_id = symbol_info["symbol_id"]

    # Fetch price and indicator data
    price_df = get_price_data(symbol_id, asset_class, timeframe, limit)
    indicator_df = get_indicator_data(symbol_id, asset_class, timeframe, limit)

    return symbol_info, price_df, indicator_df


def search_symbols(query: str, limit: int = 20) -> list[dict]:
    """
    Search for symbols across all asset classes.

    Args:
        query: Search term (partial symbol or name)
        limit: Maximum results to return

    Returns:
        List of dicts with symbol info and asset_class
    """
    results = []
    search_term = f"%{query.upper()}%"
    engine = get_engine()

    for asset_class, config in ASSET_TABLE_CONFIG.items():
        symbol_table = config.get("symbol")

        if not symbol_table:
            continue

        sql = f"""
            SELECT symbol_id, name, symbol, exchange, series
            FROM {symbol_table}
            WHERE (
                UPPER(symbol) LIKE %(term)s
                OR UPPER(name) LIKE %(term)s
            )
            AND is_active = TRUE
            LIMIT %(limit)s
        """

        try:
            with engine.connect() as conn:
                result = conn.execute(text(sql), {"term": search_term, "limit": limit})
                rows = result.fetchall()

                for row in rows:
                    results.append({
                        "symbol_id": row[0],
                        "name": row[1],
                        "symbol": row[2],
                        "exchange": row[3],
                        "series": row[4] if len(row) > 4 else None,
                        "asset_class": asset_class,
                    })
        except Exception as e:
            log(f"❌ Error searching {asset_class}: {e}")
            continue

    return results[:limit]
