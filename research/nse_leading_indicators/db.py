"""Read-only database access for this study.

Uses the project's own engine, and switches every connection to read-only
before any query, so PostgreSQL itself rejects a write.
"""

import pandas as pd
from sqlalchemy import event

from config.db_config import INDIA_EQUITY, asset_tables
from database.connection import get_engine

TABLES = asset_tables(INDIA_EQUITY)


@event.listens_for(get_engine(), "connect")
def _read_only(dbapi_connection, _record):
    dbapi_connection.set_session(readonly=True)


def frame(query: str, params=None) -> pd.DataFrame:
    with get_engine().connect() as conn:
        return pd.read_sql(query, conn, params=params)
