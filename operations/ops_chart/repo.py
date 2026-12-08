# operations/ops_chart/repo.py
"""All database access for the charting app (reads via SQLAlchemy engine)."""

import json
from functools import lru_cache

import numpy as np
import pandas as pd
from sqlalchemy import text

from database.connection import get_engine
from config.constants import BARS, DEFAULT_WATCHLIST, TIMEFRAMES
from config.db_config import PREFIXES

_KEY_COLS = ("symbol_id", "timeframe", "date")
_BOOL_COLS = ("rs_ma_rising", "rs_ma_falling")


def _check(prefix: str) -> str:
    """Table names cannot be bound parameters -> whitelist them."""
    if prefix not in PREFIXES:
        raise ValueError(f"Unknown asset class: {prefix}")
    return prefix


# ---------------------------------------------------------------- symbols
def search_symbols(prefix, query, limit=60):
    _check(prefix)
    q = query.strip()
    sql = text(f'''
        SELECT symbol_id, symbol, name, exchange
        FROM "{prefix}_symbols"
        WHERE COALESCE(is_active, TRUE)
          AND (symbol ILIKE :any OR name ILIKE :any)
        ORDER BY (symbol ILIKE :starts) DESC, symbol
        LIMIT :lim
    ''')
    with get_engine().connect() as c:
        rows = c.execute(sql, {"any": f"%{q}%", "starts": f"{q}%", "lim": limit})
        return [dict(r._mapping) for r in rows]


# ------------------------------------------------------------------- bars
@lru_cache(maxsize=None)
def indicator_columns(prefix):
    _check(prefix)
    sql = text("""
        SELECT column_name FROM information_schema.columns
        WHERE table_name = :t AND table_schema = current_schema()
        ORDER BY ordinal_position
    """)
    with get_engine().connect() as c:
        cols = [r[0] for r in c.execute(sql, {"t": f"{prefix}_indicators"})]
    return [x for x in cols if x not in _KEY_COLS]


def load_bars(prefix, symbol_id, tf_key):
    """Latest N bars: OHLCV joined with every indicator column."""
    _check(prefix)
    ind = indicator_columns(prefix)
    ind_sql = "".join(f', i."{c}"' for c in ind)
    sql = text(f'''
        SELECT * FROM (
            SELECT p.date, p.open, p.high, p.low, p.close, p.volume{ind_sql}
            FROM "{prefix}_price" p
            LEFT JOIN "{prefix}_indicators" i
                   ON i.symbol_id = p.symbol_id
                  AND i.timeframe = p.timeframe
                  AND i.date = p.date
            WHERE p.symbol_id = :sid AND p.timeframe = :tf
            ORDER BY p.date DESC
            LIMIT :lim
        ) t ORDER BY date
    ''')
    with get_engine().connect() as c:
        df = pd.read_sql(sql, c, params={
            "sid": symbol_id, "tf": TIMEFRAMES[tf_key], "lim": BARS[tf_key]})
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"])
    for col in df.columns:
        if col == "date" or col in _BOOL_COLS:
            continue
        df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
        if col in ind:                       # columns default to 0 => "no value"
            df.loc[df[col] == 0, col] = np.nan
    df = df.dropna(subset=["open", "high", "low", "close"]).reset_index(drop=True)
    return df


# ----------------------------------------------------------------- quotes
def get_quotes(items):
    """items: [(prefix, symbol_id)] -> {(prefix, symbol_id): (last, chg_pct)}"""
    by_prefix = {}
    for prefix, sid in items:
        by_prefix.setdefault(_check(prefix), []).append(sid)
    out = {}
    with get_engine().connect() as c:
        for prefix, ids in by_prefix.items():
            sql = text(f'''
                SELECT symbol_id, close, rn FROM (
                    SELECT symbol_id, close,
                           ROW_NUMBER() OVER (PARTITION BY symbol_id
                                              ORDER BY date DESC) AS rn
                    FROM "{prefix}_price"
                    WHERE timeframe = :tf
                      AND date >= CURRENT_DATE - 30
                      AND symbol_id = ANY(:ids)
                ) t WHERE rn <= 2
            ''')
            rows = c.execute(sql, {"tf": TIMEFRAMES["D"], "ids": ids}).fetchall()
            tmp = {}
            for sid, close, rn in rows:
                tmp.setdefault(sid, {})[rn] = close
            for sid, d in tmp.items():
                last, prev = d.get(1), d.get(2)
                pct = (last - prev) / prev * 100 if last and prev else 0.0
                out[(prefix, sid)] = (last, pct)
    return out


# -------------------------------------------------------------- watchlist
def _wl_id(conn, name):
    return conn.execute(
        text("SELECT watchlist_id FROM tv_watchlists WHERE name=:n"), {"n": name}
    ).scalar()


def get_watchlist(name=DEFAULT_WATCHLIST):
    sql = text("""
        SELECT i.item_id, i.section, i.asset_class, i.symbol_id, i.symbol, i.name
        FROM tv_watchlist_items i JOIN tv_watchlists w USING (watchlist_id)
        WHERE w.name = :n ORDER BY i.sort_order, i.item_id
    """)
    with get_engine().connect() as c:
        return [dict(r._mapping) for r in c.execute(sql, {"n": name})]


def add_item(section, prefix, symbol_id, symbol, sym_name, name=DEFAULT_WATCHLIST):
    _check(prefix)
    with get_engine().begin() as c:
        wid = _wl_id(c, name)
        c.execute(text("""
            INSERT INTO tv_watchlist_items
                (watchlist_id, section, asset_class, symbol_id, symbol, name,
                 sort_order)
            VALUES (:w, :s, :a, :i, :sym, :nm,
                    COALESCE((SELECT MAX(sort_order)+1 FROM tv_watchlist_items
                              WHERE watchlist_id=:w), 0))
            ON CONFLICT (watchlist_id, asset_class, symbol_id)
            DO UPDATE SET section = EXCLUDED.section
        """), {"w": wid, "s": section, "a": prefix, "i": symbol_id,
               "sym": symbol, "nm": sym_name})


def remove_item(item_id):
    with get_engine().begin() as c:
        c.execute(text("DELETE FROM tv_watchlist_items WHERE item_id=:i"),
                  {"i": item_id})


def move_item(item_id, section):
    with get_engine().begin() as c:
        c.execute(text("UPDATE tv_watchlist_items SET section=:s WHERE item_id=:i"),
                  {"s": section, "i": item_id})


# --------------------------------------------------------------- drawings
def load_drawings(prefix, symbol_id):
    _check(prefix)
    with get_engine().connect() as c:
        rows = c.execute(text("""
            SELECT drawing_id, kind, points FROM tv_drawings
            WHERE asset_class=:a AND symbol_id=:s ORDER BY drawing_id
        """), {"a": prefix, "s": symbol_id})
        return [{"id": r[0], "kind": r[1], "pts": r[2]} for r in rows]


def save_drawing(prefix, symbol_id, kind, points):
    _check(prefix)
    with get_engine().begin() as c:
        return c.execute(text("""
            INSERT INTO tv_drawings (asset_class, symbol_id, kind, points)
            VALUES (:a, :s, :k, CAST(:p AS jsonb)) RETURNING drawing_id
        """), {"a": prefix, "s": symbol_id, "k": kind,
               "p": json.dumps(points)}).scalar()


def delete_drawing(drawing_id):
    with get_engine().begin() as c:
        c.execute(text("DELETE FROM tv_drawings WHERE drawing_id=:i"),
                  {"i": drawing_id})


def clear_drawings(prefix, symbol_id):
    _check(prefix)
    with get_engine().begin() as c:
        c.execute(text("DELETE FROM tv_drawings WHERE asset_class=:a AND symbol_id=:s"),
                  {"a": prefix, "s": symbol_id})
