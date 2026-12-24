"""Shared read and bulk-write helpers.

Reads borrow a connection from the SQLAlchemy pool and always return it.
Bulk writes stream a DataFrame through COPY into a temporary table and then
issue a single `INSERT ... ON CONFLICT`, so cost no longer scales with one
network round trip per row.
"""

import io
from collections.abc import Generator, Iterable, Sequence
from contextlib import contextmanager
from typing import Any

import pandas as pd
from psycopg2 import sql

from database.connection import get_engine

Query = str | sql.Composable

_NULL = r"\N"
COPY_CHUNK_ROWS = 100_000


# ---------------------------------------------------------------- reads

@contextmanager
def read_cursor() -> Generator[Any, None, None]:
    """Yield a cursor on a pooled read connection; the pool resets it on return."""
    conn = get_engine().raw_connection()
    try:
        with conn.cursor() as cur:
            yield cur
    finally:
        conn.close()


def _rows(cur) -> list[dict[str, Any]]:
    names = [column[0] for column in cur.description]
    return [dict(zip(names, row, strict=True)) for row in cur.fetchall()]


def fetch_rows(query: Query, params: Any = None, cur=None) -> list[dict[str, Any]]:
    """Run a query and return dictionaries. Pass `cur` to reuse a connection."""
    if cur is not None:
        cur.execute(query, params)
        return _rows(cur)
    with read_cursor() as own:
        own.execute(query, params)
        return _rows(own)


def fetch_one(query: Query, params: Any = None, cur=None) -> dict[str, Any] | None:
    """Return the first row as a dictionary, or None."""
    rows = fetch_rows(query, params, cur)
    return rows[0] if rows else None


def fetch_frame(query: str, params: Any = None) -> pd.DataFrame:
    """Run a query and return a DataFrame."""
    return pd.read_sql(query, get_engine(), params=params)


# ---------------------------------------------------------------- bulk writes

def upsert_frame(
    conn,
    table: str,
    frame: pd.DataFrame,
    conflict: Sequence[str],
    *,
    update: Iterable[str] | None = None,
    skip_unchanged: bool = True,
) -> int:
    """Bulk upsert `frame` into `table` and return the rows inserted or changed.

    Args:
        conn: Open psycopg2 connection. The caller owns the transaction.
        frame: Columns must match table column names; NaN/None become NULL.
        conflict: Unique-key columns. `frame` must not repeat a key.
        update: Columns to overwrite on conflict (default: all non-key
            columns). An empty iterable means "insert only".
        skip_unchanged: Leave rows whose values are already identical alone.
            Daily refreshes recompute full history but usually change one bar
            per symbol, so this avoids rewriting the whole table.
    """
    if frame.empty:
        return 0

    columns = list(frame.columns)
    updates = (
        [column for column in columns if column not in conflict]
        if update is None
        else list(update)
    )

    def idents(names: Iterable[str], prefix: str | None = None) -> sql.Composed:
        return sql.SQL(", ").join(
            sql.Identifier(prefix, name) if prefix else sql.Identifier(name)
            for name in names
        )

    target, stage = sql.Identifier(table), sql.Identifier("_stage")
    if updates:
        action = sql.SQL("DO UPDATE SET {}").format(
            sql.SQL(", ").join(
                sql.SQL("{0} = EXCLUDED.{0}").format(sql.Identifier(name))
                for name in updates
            )
        )
        if skip_unchanged:
            action += sql.SQL(" WHERE ({}) IS DISTINCT FROM ({})").format(
                idents(updates, table), idents(updates, "excluded")
            )
    else:
        action = sql.SQL("DO NOTHING")

    with conn.cursor() as cur:
        cur.execute(
            sql.SQL(
                "CREATE TEMP TABLE {} ON COMMIT DROP AS SELECT {} FROM {} WITH NO DATA"
            ).format(stage, idents(columns), target)
        )
        copy = (
            sql.SQL("COPY {} ({}) FROM STDIN WITH (FORMAT csv, NULL {})")
            .format(stage, idents(columns), sql.Literal(_NULL))
            .as_string(conn)
        )
        # Chunks keep only a slice of a large frame in memory as text.
        for start in range(0, len(frame), COPY_CHUNK_ROWS):
            buffer = io.StringIO()
            frame.iloc[start:start + COPY_CHUNK_ROWS].to_csv(
                buffer, index=False, header=False, na_rep=_NULL
            )
            buffer.seek(0)
            cur.copy_expert(copy, buffer)
        cur.execute(
            sql.SQL("INSERT INTO {} ({}) SELECT {} FROM {} ON CONFLICT ({}) {}").format(
                target, idents(columns), idents(columns), stage, idents(conflict), action
            )
        )
        changed = cur.rowcount
        cur.execute(sql.SQL("DROP TABLE {}").format(stage))
    return changed
