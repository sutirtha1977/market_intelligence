"""Read models for the symbol directory and symbol pickers."""

from typing import Any

from config.db_config import asset_tables
from database.equity.symbols_info import SYMBOL_INFO_COLUMNS
from database.query import fetch_one, fetch_rows

MAX_PAGE_SIZE = 500


def _info_columns(names) -> str:
    """Info columns are mixed case, so they must be quoted."""
    return ", ".join(f'i."{name}"' for name in names)


def list_active_symbols(asset_key: str) -> list[dict[str, Any]]:
    """Active symbols for a picker: symbol_id, symbol, name."""
    return fetch_rows(
        f"""
        SELECT symbol_id, symbol, COALESCE(name, '') AS name
        FROM {asset_tables(asset_key)["symbol"]}
        WHERE is_active = TRUE AND symbol IS NOT NULL
        ORDER BY symbol
        """
    )


def get_directory_overview(asset_key: str) -> dict[str, Any]:
    """Universe counts and filter options, read in one statement."""
    tables = asset_tables(asset_key)
    return fetch_one(
        f"""
        SELECT COUNT(*) AS total,
               COUNT(*) FILTER (WHERE s.is_active) AS active,
               COUNT(*) FILTER (WHERE NOT s.is_active) AS inactive,
               COUNT(i.symbol_id) AS with_info,
               COALESCE(ARRAY_AGG(DISTINCT s.exchange ORDER BY s.exchange)
                   FILTER (WHERE TRIM(s.exchange) <> ''), '{{}}') AS exchanges,
               COALESCE(ARRAY_AGG(DISTINCT i.sector ORDER BY i.sector)
                   FILTER (WHERE TRIM(i.sector) <> ''), '{{}}') AS sectors
        FROM {tables["symbol"]} s
        LEFT JOIN {tables["info"]} i ON i.symbol_id = s.symbol_id
        """
    )


def _like(term: str) -> str:
    """Treat %, _ and backslash typed by the user as ordinary characters."""
    for character in ("\\", "%", "_"):
        term = term.replace(character, f"\\{character}")
    return f"%{term}%"


def get_symbol_page(
    asset_key: str,
    search: str = "",
    status: str = "All",
    exchange: str | None = None,
    sector: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    """One filtered directory page plus the total match count."""
    tables = asset_tables(asset_key)
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), MAX_PAGE_SIZE))

    conditions = ["TRUE"]
    params: dict[str, Any] = {"limit": page_size, "offset": (page - 1) * page_size}
    if search.strip():
        conditions.append("(s.symbol ILIKE %(search)s OR s.name ILIKE %(search)s)")
        params["search"] = _like(search.strip())
    if status in ("Active", "Inactive"):
        conditions.append("s.is_active = %(active)s")
        params["active"] = status == "Active"
    if exchange:
        conditions.append("s.exchange = %(exchange)s")
        params["exchange"] = exchange
    if sector:
        conditions.append("i.sector = %(sector)s")
        params["sector"] = sector

    source = f"""
        FROM {tables["symbol"]} s
        LEFT JOIN {tables["info"]} i ON i.symbol_id = s.symbol_id
        WHERE {" AND ".join(conditions)}
    """
    records = fetch_rows(
        f"""
        SELECT s.symbol_id, s.symbol, s.name, s.exchange, s.series,
               s.is_active, s.is_future,
               {_info_columns(["sector", "industry", "marketCap"])},
               i.symbol_id IS NOT NULL AS has_info,
               COUNT(*) OVER () AS total_records
        {source}
        ORDER BY s.is_active DESC, s.symbol ASC NULLS LAST, s.symbol_id
        LIMIT %(limit)s OFFSET %(offset)s
        """,
        params,
    )
    if records:
        total = records[0]["total_records"]
        for record in records:
            del record["total_records"]
    elif page > 1:  # past the last page: the window count has no row to sit on
        total = fetch_one(f"SELECT COUNT(*) AS total {source}", params)["total"]
    else:
        total = 0
    return {
        "records": records,
        "total_records": total,
        "total_pages": max(1, -(-total // page_size)),
        "page": page,
        "page_size": page_size,
    }


def get_symbol_details(asset_key: str, symbol_id: int) -> dict[str, Any] | None:
    """Identity and full company profile for one symbol."""
    tables = asset_tables(asset_key)
    return fetch_one(
        f"""
        SELECT s.symbol_id, s.symbol, s.name, s.exchange, s.series,
               s.is_active, s.is_future, {_info_columns(SYMBOL_INFO_COLUMNS)}
        FROM {tables["symbol"]} s
        LEFT JOIN {tables["info"]} i ON i.symbol_id = s.symbol_id
        WHERE s.symbol_id = %s
        """,
        (int(symbol_id),),
    )
