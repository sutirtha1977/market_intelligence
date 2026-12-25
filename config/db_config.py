"""Asset universe and table mapping.

Every asset prefix owns four tables with the same naming pattern, so the
mapping is derived once here and reused by the schema and service layers.
Connection settings live in `config/settings.py`.
"""

# Display label -> asset key, in the order shown in the UI.
ASSET_CHOICE_MAP = {
    "INDIA Equity": "yahoo_india_equity",
    "INDIA Index": "yahoo_india_index",
    "USA Equity": "yahoo_usa_equity",
    "GLOBAL Index": "yahoo_global_index",
    "Commodity": "yahoo_commodity",
    "Crypto": "yahoo_crypto",
    "Forex": "yahoo_forex",
}

NSE_INDEX = "nse_india_index"
INDIA_EQUITY = "yahoo_india_equity"
GLOBAL_INDEX = "yahoo_global_index"
COMMODITY = "yahoo_commodity"
CRYPTO = "yahoo_crypto"
FOREX = "yahoo_forex"

# Markets whose prices need more than two decimals (EUR/USD, DOGE, natural gas).
FINE_PRICE_ASSETS = frozenset({COMMODITY, CRYPTO, FOREX})

# Asset keys that own symbol, info, price and indicator tables.
ASSET_KEYS = (
    "yahoo_india_equity",
    "yahoo_usa_equity",
    "yahoo_global_index",
    "yahoo_india_index",
    "yahoo_commodity",
    "yahoo_crypto",
    "yahoo_forex",
    NSE_INDEX,
)


def _asset_tables(prefix: str) -> dict[str, str]:
    return {
        "symbol": f"{prefix}_symbols",
        "price": f"{prefix}_price",
        "indicator": f"{prefix}_indicators",
        "info": f"{prefix}_symbols_info",
    }


ASSET_TABLE_CONFIG: dict[str, dict[str, str]] = {
    **{key: _asset_tables(key) for key in ASSET_KEYS},
    "scanner": {"signals": "scanner_signals"},
    "reference": {
        "currency_master": "currency_master",
        "nse_holidays": "nse_holidays",
    },
}
ASSET_TABLE_CONFIG[NSE_INDEX].update(
    constituents="nse_india_index_constituents",
    srt="nse_india_index_srt",
    vix="nse_vix_features",
)


def stored_decimals(asset_key: str) -> int:
    """Decimal places kept for an asset's prices and indicators."""
    return 8 if asset_key in FINE_PRICE_ASSETS else 2


def asset_tables(asset_key: str) -> dict[str, str]:
    """Return the table mapping for an asset key, rejecting unknown keys.

    Table names are interpolated into SQL, so every caller goes through this
    allow-list rather than trusting its input.
    """
    if asset_key not in ASSET_KEYS:
        raise ValueError(f"Unknown asset type: {asset_key!r}")
    return ASSET_TABLE_CONFIG[asset_key]


# Worksheet name in data/symbols_master.xlsx -> asset key.
SYMBOL_SHEETS = {key.upper(): key for key in ASSET_KEYS}
SYMBOL_SHEET_COLUMNS = ["symbol", "name", "series", "exchange"]
