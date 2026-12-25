"""Shared fixtures.

Database tests run only against a database whose name contains "test", so they
can never touch real market data:

    createdb market_intelligence_test
    MI_DB_NAME=market_intelligence_test pytest
"""

import numpy as np
import pandas as pd
import pytest

from config.settings import database_settings


def _database_available() -> bool:
    if "test" not in str(database_settings()["dbname"]).lower():
        return False
    from database.connection import get_db_connection_cm

    try:
        with get_db_connection_cm():
            return True
    except Exception:
        return False


@pytest.fixture(autouse=True)
def bhavcopy_folder(tmp_path, monkeypatch):
    """Point the bhavcopy folder at a temporary one, so no test can touch real downloads."""
    from services.nse import nse_bhavcopy_service

    folder = tmp_path / "bhavcopy"
    folder.mkdir()
    monkeypatch.setattr(nse_bhavcopy_service, "NSE_SEC_BHAVDATA_DIR", folder)
    return folder


@pytest.fixture(scope="session")
def schema():
    """Create the schema once, or skip when no test database is configured."""
    if not _database_available():
        pytest.skip('needs a reachable database with "test" in its name (MI_DB_NAME)')
    from database.create_equity_database import create_equity_database

    create_equity_database(drop_existing=True)


@pytest.fixture
def db(schema):
    """Empty tables and a helper that runs SQL and returns rows."""
    from config.db_config import ASSET_KEYS, asset_tables
    from database.connection import get_db_connection_cm

    def run(query, params=None):
        with get_db_connection_cm() as conn, conn.cursor() as cur:
            cur.execute(query, params)
            return cur.fetchall() if cur.description else []

    symbols = ", ".join(asset_tables(key)["symbol"] for key in ASSET_KEYS)
    run(f"TRUNCATE {symbols}, scanner_signals, nse_vix_features, nse_holidays RESTART IDENTITY CASCADE")
    return run


@pytest.fixture
def daily_bars():
    """Factory for deterministic daily OHLCV bars ending on 24 Dec 2026."""

    def make(count: int = 400, seed: int = 1, start: float = 500.0) -> pd.DataFrame:
        rng = np.random.default_rng(seed)
        close = (start * np.exp(np.cumsum(rng.normal(0, 0.015, count)))).round(2)
        opened = np.r_[close[0], close[:-1]]
        return pd.DataFrame({
            "date": pd.bdate_range(end="2026-12-24", periods=count),
            "open": opened,
            "high": (np.maximum(opened, close) * 1.01).round(2),
            "low": (np.minimum(opened, close) * 0.99).round(2),
            "close": close,
            "adj_close": close,
            "volume": rng.integers(1_000, 100_000, count),
        })

    return make


@pytest.fixture
def add_symbol(db, daily_bars):
    """Insert a symbol with daily and weekly prices; returns its symbol_id."""
    from database.connection import get_db_connection_cm
    from database.query import upsert_frame
    from services.nse.nse_data_service import upsert_weekly_monthly_ohlc

    def add(prefix: str, symbol: str, name: str = "", exchange: str = "NSE", bars: int = 400, seed: int = 1):
        [(symbol_id,)] = db(
            f"INSERT INTO {prefix}_symbols (symbol, name, exchange) VALUES (%s, %s, %s) RETURNING symbol_id",
            (symbol, name or symbol, exchange),
        )
        if bars:
            frame = daily_bars(bars, seed).assign(symbol_id=symbol_id, timeframe="1d")
            with get_db_connection_cm() as conn:
                upsert_frame(conn, f"{prefix}_price", frame, ["symbol_id", "timeframe", "date"])
            upsert_weekly_monthly_ohlc(f"{prefix}_price")
        return symbol_id

    return add
