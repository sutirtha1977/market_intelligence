# services/symbol/symbol_query_service.py

from typing import Any

from psycopg2 import sql

from database.connection import get_db_connection_cm
from config.db_config import ASSET_TABLE_CONFIG
from database.equity.symbols import SYMBOL_TABLES
from database.equity.symbols_info import SYMBOL_INFO_COLUMNS


# =========================================================
# CONFIGURATION
# =========================================================

ALLOWED_SYMBOL_TABLES = set(SYMBOL_TABLES)

INFO_COLUMNS = list(SYMBOL_INFO_COLUMNS.keys())


# =========================================================
# ASSET TYPE CONFIGURATION
# =========================================================

def get_asset_types() -> dict[str, str]:

    asset_types = {}

    for asset_type, config in ASSET_TABLE_CONFIG.items():

        symbol_table = config.get("symbol")

        if symbol_table in ALLOWED_SYMBOL_TABLES:
            asset_types[asset_type] = symbol_table

    return asset_types


# =========================================================
# VALIDATE SYMBOL TABLE
# =========================================================

def validate_symbol_table(symbol_table: str) -> str:

    if symbol_table not in ALLOWED_SYMBOL_TABLES:
        raise ValueError(
            f"Unsupported symbol table: {symbol_table}"
        )

    return symbol_table


# =========================================================
# GET INFO TABLE
# =========================================================

def get_info_table_name(symbol_table: str) -> str:

    validate_symbol_table(symbol_table)

    for config in ASSET_TABLE_CONFIG.values():

        if config.get("symbol") == symbol_table:

            info_table = config.get("info")

            if not info_table:
                raise ValueError(
                    f"Info table configuration missing "
                    f"for {symbol_table}"
                )

            return info_table

    raise ValueError(
        f"Info table mapping not found: {symbol_table}"
    )


# =========================================================
# CONVERT CURSOR RESULTS TO DICTIONARIES
# =========================================================

def rows_to_dicts(cursor) -> list[dict[str, Any]]:

    columns = [
        description[0]
        for description in cursor.description
    ]

    return [
        dict(zip(columns, row))
        for row in cursor.fetchall()
    ]


# =========================================================
# FILTER OPTIONS
# =========================================================

def get_symbol_filter_options(
    symbol_table: str,
) -> dict[str, list[str]]:

    validate_symbol_table(symbol_table)

    info_table = get_info_table_name(symbol_table)

    exchange_query = sql.SQL("""
        SELECT DISTINCT exchange
        FROM {}
        WHERE exchange IS NOT NULL
          AND TRIM(exchange) <> ''
        ORDER BY exchange;
    """).format(
        sql.Identifier(symbol_table)
    )

    sector_query = sql.SQL("""
        SELECT DISTINCT i.sector
        FROM {} s
        INNER JOIN {} i
            ON i.symbol_id = s.symbol_id
        WHERE i.sector IS NOT NULL
          AND TRIM(i.sector) <> ''
        ORDER BY i.sector;
    """).format(
        sql.Identifier(symbol_table),
        sql.Identifier(info_table),
    )

    with get_db_connection_cm() as conn:

        with conn.cursor() as cur:

            cur.execute(exchange_query)

            exchanges = [
                row[0]
                for row in cur.fetchall()
            ]

            cur.execute(sector_query)

            sectors = [
                row[0]
                for row in cur.fetchall()
            ]

    return {
        "exchanges": exchanges,
        "sectors": sectors,
    }


# =========================================================
# SYMBOL DIRECTORY
# =========================================================


def get_symbol_page(
    symbol_table: str,
    search: str = "",
    status: str = "All",
    exchange: str | None = None,
    sector: str | None = None,
    has_info: str = "All",
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:

    validate_symbol_table(symbol_table)

    info_table = get_info_table_name(symbol_table)

    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 500))

    offset = (page - 1) * page_size

    conditions = []
    params = []

    # -----------------------------------------------------
    # SEARCH
    # -----------------------------------------------------

    if search.strip():

        conditions.append(
            sql.SQL("""
                (
                    s.symbol ILIKE %s
                    OR s.name ILIKE %s
                )
            """)
        )

        search_value = f"%{search.strip()}%"

        params.extend([
            search_value,
            search_value,
        ])

    # -----------------------------------------------------
    # STATUS
    # -----------------------------------------------------

    if status == "Active":

        conditions.append(
            sql.SQL("s.is_active = TRUE")
        )

    elif status == "Inactive":

        conditions.append(
            sql.SQL("s.is_active = FALSE")
        )

    # -----------------------------------------------------
    # EXCHANGE
    # -----------------------------------------------------

    if exchange:

        conditions.append(
            sql.SQL("s.exchange = %s")
        )

        params.append(exchange)

    # -----------------------------------------------------
    # SECTOR
    # -----------------------------------------------------

    if sector:

        conditions.append(
            sql.SQL("i.{} = %s").format(
                sql.Identifier("sector")
            )
        )

        params.append(sector)

    # -----------------------------------------------------
    # INFO AVAILABILITY
    # -----------------------------------------------------

    if has_info == "Available":

        conditions.append(
            sql.SQL("i.symbol_id IS NOT NULL")
        )

    elif has_info == "Missing":

        conditions.append(
            sql.SQL("i.symbol_id IS NULL")
        )

    # -----------------------------------------------------
    # WHERE CLAUSE
    # -----------------------------------------------------

    where_clause = (
        sql.SQL("WHERE ")
        + sql.SQL(" AND ").join(conditions)
        if conditions
        else sql.SQL("")
    )

    # -----------------------------------------------------
    # COUNT QUERY
    # -----------------------------------------------------

    count_query = sql.SQL("""
        SELECT COUNT(*)
        FROM {} s
        LEFT JOIN {} i
            ON i.symbol_id = s.symbol_id
        {}
    """).format(
        sql.Identifier(symbol_table),
        sql.Identifier(info_table),
        where_clause,
    )

    # -----------------------------------------------------
    # DIRECTORY INFORMATION COLUMNS
    # IMPORTANT: Identifier handles mixed-case names.
    # -----------------------------------------------------

    directory_info_columns = [
        "sector",
        "industry",
        "marketCap",
    ]

    info_select = sql.SQL(", ").join(
        sql.SQL("i.{}").format(
            sql.Identifier(column)
        )
        for column in directory_info_columns
    )

    # -----------------------------------------------------
    # DIRECTORY DATA QUERY
    # -----------------------------------------------------

    data_query = sql.SQL("""
        SELECT
            s.symbol_id,
            s.symbol,
            s.name,
            s.exchange,
            s.series,
            s.is_active,
            s.is_future,
            {},
            CASE
                WHEN i.symbol_id IS NULL THEN FALSE
                ELSE TRUE
            END AS has_info

        FROM {} s

        LEFT JOIN {} i
            ON i.symbol_id = s.symbol_id

        {}

        ORDER BY
            s.is_active DESC,
            s.symbol ASC NULLS LAST

        LIMIT %s OFFSET %s;
    """).format(
        info_select,
        sql.Identifier(symbol_table),
        sql.Identifier(info_table),
        where_clause,
    )

    # -----------------------------------------------------
    # EXECUTE
    # -----------------------------------------------------

    with get_db_connection_cm() as conn:

        with conn.cursor() as cur:

            # Total matching records
            cur.execute(
                count_query,
                params,
            )

            count_row = cur.fetchone()

            total_records = (
                int(count_row[0])
                if count_row is not None
                else 0
            )

            # Paginated directory records
            cur.execute(
                data_query,
                [*params, page_size, offset],
            )

            records = rows_to_dicts(cur)

    # -----------------------------------------------------
    # PAGINATION
    # -----------------------------------------------------

    total_pages = max(
        1,
        (total_records + page_size - 1) // page_size,
    )

    return {
        "records": records,
        "total_records": total_records,
        "total_pages": total_pages,
        "page": page,
        "page_size": page_size,
    }


# =========================================================
# SYMBOL SUMMARY
# =========================================================

def get_symbol_summary(
    symbol_table: str,
) -> dict[str, int]:

    validate_symbol_table(symbol_table)

    info_table = get_info_table_name(symbol_table)

    query = sql.SQL("""
        SELECT
            COUNT(*) AS total_symbols,

            COUNT(*) FILTER (
                WHERE s.is_active = TRUE
            ) AS active_symbols,

            COUNT(*) FILTER (
                WHERE s.is_active = FALSE
            ) AS inactive_symbols,

            COUNT(i.symbol_id) AS symbols_with_info

        FROM {} s

        LEFT JOIN {} i
            ON i.symbol_id = s.symbol_id;
    """).format(
        sql.Identifier(symbol_table),
        sql.Identifier(info_table),
    )

    with get_db_connection_cm() as conn:

        with conn.cursor() as cur:

            cur.execute(query)

            row = cur.fetchone()

    if row is None:
        return {
            "total": 0,
            "active": 0,
            "inactive": 0,
            "with_info": 0,
        }

    return {
        "total": row[0] or 0,
        "active": row[1] or 0,
        "inactive": row[2] or 0,
        "with_info": row[3] or 0,
    }


# =========================================================
# SELECTED SYMBOL DETAILS
# =========================================================

def get_symbol_details(
    symbol_table: str,
    symbol_id: int,
) -> dict[str, Any] | None:

    validate_symbol_table(symbol_table)

    info_table = get_info_table_name(symbol_table)

    info_select = sql.SQL(", ").join(
        sql.SQL("i.{}").format(
            sql.Identifier(column)
        )
        for column in INFO_COLUMNS
    )

    query = sql.SQL("""
        SELECT
            s.symbol_id,
            s.symbol,
            s.name,
            s.exchange,
            s.series,
            s.is_active,
            s.is_future,
            {}
        FROM {} s
        LEFT JOIN {} i
            ON i.symbol_id = s.symbol_id
        WHERE s.symbol_id = %s;
    """).format(
        info_select,
        sql.Identifier(symbol_table),
        sql.Identifier(info_table),
    )

    with get_db_connection_cm() as conn:

        with conn.cursor() as cur:

            cur.execute(
                query,
                (symbol_id,),
            )

            result = rows_to_dicts(cur)

    return result[0] if result else None
