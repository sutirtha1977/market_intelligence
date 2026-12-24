# services/chart/symbol_loader.py

"""
Symbol loading service for chart operations.
Fetches symbol lists by asset class.
"""

from sqlalchemy import text
from database.connection import get_engine
from config.db_config import ASSET_TABLE_CONFIG
from config.logger import log


def get_symbols_for_asset_class(asset_class: str, limit: int = 10000) -> list[dict]:
    """
    Get all active symbols for a specific asset class.

    Args:
        asset_class: Asset class key (e.g., 'yahoo_india_equity')
        limit: Maximum symbols to return

    Returns:
        List of dicts with symbol_id, symbol, name, exchange
    """
    if asset_class not in ASSET_TABLE_CONFIG:
        log(f"❌ Invalid asset class: {asset_class}")
        return []

    config = ASSET_TABLE_CONFIG[asset_class]
    symbol_table = config.get("symbol")

    if not symbol_table:
        log(f"❌ No symbol table for asset class: {asset_class}")
        return []

    query = f"""
        SELECT symbol_id, symbol, name, exchange, series
        FROM {symbol_table}
        WHERE is_active = TRUE
        ORDER BY symbol
        LIMIT :limit
    """

    try:
        engine = get_engine()
        with engine.connect() as conn:
            result = conn.execute(text(query), {"limit": limit})
            rows = result.fetchall()

            symbols = []
            for row in rows:
                symbols.append({
                    "symbol_id": row[0],
                    "symbol": row[1],
                    "name": row[2],
                    "exchange": row[3],
                    "series": row[4] if len(row) > 4 else None,
                })

            return symbols

    except Exception as e:
        log(f"❌ Error loading symbols for {asset_class}: {e}")
        return []
