"""NSE trading-holiday calendar maintenance."""

import pandas as pd
from psycopg2 import sql

from config.db_config import ASSET_TABLE_CONFIG
from config.logger import log
from config.paths import NSE_HOLIDAYS
from database.connection import get_db_connection_cm
from database.query import upsert_frame
from services.common.validation_service import validate_dataframe_columns


def read_holiday_file(path=NSE_HOLIDAYS) -> pd.DataFrame:
    """Validate the CSV and return holiday_date, day_name, holiday_name."""
    raw = pd.read_csv(path)
    validate_dataframe_columns(raw, ["Date", "Day", "Holiday"], "NSE holiday file")

    holidays = pd.DataFrame({
        "holiday_date": pd.to_datetime(raw["Date"], format="%d/%m/%y", errors="coerce"),
        "day_name": raw["Day"].astype("string").str.strip().replace("", pd.NA),
        "holiday_name": raw["Holiday"].astype("string").str.strip(),
    })
    invalid = int(holidays["holiday_date"].isna().sum())
    if invalid:
        raise ValueError(f"Found {invalid} invalid holiday dates in CSV")
    if holidays["holiday_name"].fillna("").eq("").any():
        raise ValueError("Holiday name cannot be empty")
    return holidays.drop_duplicates("holiday_date", keep="last")


def upsert_nse_holidays() -> int:
    """Replace the stored calendar with the CSV contents."""
    holidays = read_holiday_file()
    table = ASSET_TABLE_CONFIG["reference"]["nse_holidays"]
    with get_db_connection_cm() as conn:
        with conn.cursor() as cur:
            cur.execute(sql.SQL("TRUNCATE TABLE {}").format(sql.Identifier(table)))
        upsert_frame(conn, table, holidays, ["holiday_date"])
    log(f"NSE holidays refreshed | records={len(holidays)}")
    return len(holidays)
