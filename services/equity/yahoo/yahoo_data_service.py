# services/equity/yahoo/yahoo_data_service.py

from datetime import date as Date, datetime, timedelta
from typing import Dict, Optional
from config.logger import log
from database.connection import get_db_connection_cm, get_engine
from config.db_config import ASSET_TABLE_CONFIG
from database.equity.indicators import INDICATOR_COLUMNS
import pandas as pd
from psycopg2 import sql

# --------------------------------------------------------------------------
def get_latest_symbol_price(
    asset_key: str,
    symbol: str,
    timeframe: str = "1d"
) -> Optional[Dict]:
    """
    Fetch the latest available price record for a symbol.

    Parameters
    ----------
    asset_key : str
        Asset key from ASSET_TABLE_CONFIG.
    symbol : str
        Symbol to fetch, e.g. RELIANCE.NS, AAPL, NIFTY 50.
    timeframe : str
        Price timeframe: 1d, 1wk, 1mo, etc.

    Returns
    -------
    Optional[Dict]
        Latest price record or None if not found.
    """

    try:

        # -------------------------------------------------
        # VALIDATE INPUTS
        # -------------------------------------------------

        if not asset_key or not symbol:
            log("❌ Missing asset_key or symbol")
            return None

        tables = ASSET_TABLE_CONFIG.get(asset_key)

        if not tables:
            log(f"❌ Invalid asset_key: {asset_key}")
            return None

        symbol_table = tables.get("symbol")
        price_table = tables.get("price")

        if not symbol_table or not price_table:
            log(f"❌ Missing symbol/price table configuration: {asset_key}")
            return None

        # -------------------------------------------------
        # FETCH LATEST PRICE
        # -------------------------------------------------

        query = sql.SQL("""
            SELECT
                s.symbol_id,
                s.name,
                s.symbol,
                s.exchange,

                p.timeframe,
                p.date,

                p.open,
                p.high,
                p.low,
                p.close,
                p.adj_close,

                COALESCE(NULLIF(p.adj_close, 0), p.close)
                    AS effective_close,

                p.volume,
                p.delv_pct,
                p.pct_price_change

            FROM {} s

            JOIN {} p
                ON p.symbol_id = s.symbol_id

            WHERE UPPER(TRIM(s.symbol)) = UPPER(TRIM(%s))
              AND p.timeframe = %s

            ORDER BY p.date DESC

            LIMIT 1
        """).format(
            sql.Identifier(symbol_table),
            sql.Identifier(price_table)
        )
        with get_db_connection_cm() as conn:

            with conn.cursor() as cur:

                cur.execute(query, (symbol, timeframe))

                row = cur.fetchone()

                if not row:
                    log(
                        f"⚠️ No price data found for "
                        f"{asset_key} / {symbol} / {timeframe}"
                    )
                    return None

                description = cur.description
                if description is None:
                    raise RuntimeError("Query returned no column metadata")

                columns = [desc[0] for desc in description]

                return dict(zip(columns, row))

    except Exception as e:

        log(
            f"❌ Error fetching latest price for "
            f"{asset_key} / {symbol}: {e}"
        )

        return None

# --------------------------------------------------------------------------
def fetch_next_nse_holiday(cur) -> Optional[Dict]:
    try:
        holidays_table = ASSET_TABLE_CONFIG["reference"]["nse_holidays"]
        cur.execute(
            f"""
            SELECT holiday_date, day_name, holiday_name
            FROM {holidays_table}
            WHERE holiday_date >= CURRENT_DATE
            ORDER BY holiday_date
            LIMIT 1
            """
        )
        row = cur.fetchone()
        if row:
            holiday_date, day_name, holiday_name = row
            return {
                "date": holiday_date.strftime("%d %b %Y"),
                "day": day_name,
                "name": holiday_name,
            }
        return None
    except Exception as e:
        log(f"❌ Error in fetch_next_nse_holiday: {e}")
        return None
# --------------------------------------------------------------------------
def get_market_data() -> Dict:
    from services.nse.nse_vix_service import get_vix_last_n_days_new
    from services.nse.nse_data_service import get_index_srt, get_all_index_srt

    dashboard: Dict = {}
    try:
        with get_db_connection_cm() as conn:
            with conn.cursor() as cur:
                dashboard["vix_data"] = get_vix_last_n_days_new(cur, 1)
                dashboard["next_holiday"] = fetch_next_nse_holiday(cur)
                dashboard["nifty50_srt"] = get_index_srt("NIFTY 50")
                dashboard["all_index_srt"] = get_all_index_srt()
                dashboard["USD/INR"] = get_latest_symbol_price("yahoo_forex", "USDINR=X", "1d")
                dashboard["GOLD"] = get_latest_symbol_price("yahoo_commodity", "GC=F", "1d")
                return dashboard
    except Exception as e:
        log(f"❌ Error fetching market data: {e}")
        return {}
# --------------------------------------------------------------------------
def fetch_asset_data(
    symbol_id: int,
    asset_key: str,
    days: int = 90,
    timeframe: str = "1d"
) -> pd.DataFrame:
    try:
        tables = ASSET_TABLE_CONFIG[asset_key]
        price_table = tables["price"]
        indicator_table = tables["indicator"]
        engine = get_engine()
        query = f"""
            SELECT *
            FROM (
                SELECT 
                    p.date, p.open, p.high, p.low,
                    COALESCE(NULLIF(p.adj_close, 0), p.close) AS close,
                    i.ema_rsi_9_3, 
                    i.wma_rsi_9_21, 
                    i.rsi_9,
                    i.rsi_3,
                    i.ema_9,
                    i.bb_upper, i.bb_middle, i.bb_lower,
                    i.rs, i.rs_ma
                FROM {price_table} p
                LEFT JOIN {indicator_table} i
                    ON p.symbol_id = i.symbol_id
                    AND p.timeframe = i.timeframe
                    AND p.date = i.date
                WHERE p.symbol_id = %(symbol_id)s
                  AND p.timeframe = %(timeframe)s
                ORDER BY p.date DESC
                LIMIT %(days)s
            ) sub
            ORDER BY date ASC
        """
        df = pd.read_sql(
            query,
            engine,
            params={"symbol_id": int(symbol_id), "timeframe": timeframe, "days": days}
        )
        df["date"] = pd.to_datetime(df["date"])
        return df
    except Exception as e:
        log(f"❌ Error fetching stock data for symbol_id {symbol_id}, asset_key {asset_key}: {e}")
        return pd.DataFrame()
# --------------------------------------------------------------------------
def fetch_asset_data_around_date(
    symbol_id: int,
    asset_key: str,
    date: str | Date | datetime | pd.Timestamp,
    daysahead: int,
    daysback: int,
) -> pd.DataFrame:
    """Fetch daily and weekly price/indicator rows around a calendar date."""

    tables = ASSET_TABLE_CONFIG.get(asset_key)
    if not tables or "price" not in tables or "indicator" not in tables:
        raise ValueError(f"Invalid asset_key for price data: {asset_key}")

    try:
        symbol_id = int(symbol_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("symbol_id must be an integer") from exc

    if daysahead < 0 or daysback < 0:
        raise ValueError("daysahead and daysback must be non-negative")

    parsed_date = pd.to_datetime(date, errors="raise")
    if pd.isna(parsed_date):
        raise ValueError("date must be a valid calendar date")

    signal_date = parsed_date.date()
    start_date = signal_date - timedelta(days=daysback)
    end_date = signal_date + timedelta(days=daysahead)
    price_table = tables["price"]
    indicator_table = tables["indicator"]
    indicator_columns = ",\n                    ".join(
        f"i.{column}" for column in INDICATOR_COLUMNS
    )

    query = f"""
        SELECT
            p.symbol_id,
            p.timeframe,
            p.date,
            p.open,
            p.high,
            p.low,
            p.close AS raw_close,
            p.adj_close,
            COALESCE(NULLIF(p.adj_close, 0), p.close) AS close,
            p.volume,
            p.delv_pct,
            p.pct_price_change,
            {indicator_columns}
        FROM {price_table} p
        LEFT JOIN {indicator_table} i
            ON i.symbol_id = p.symbol_id
            AND i.timeframe = p.timeframe
            AND i.date = p.date
        WHERE p.symbol_id = %(symbol_id)s
          AND p.timeframe IN ('1d', '1wk')
          AND p.date BETWEEN %(start_date)s AND %(end_date)s
        ORDER BY p.timeframe, p.date
    """

    try:
        df = pd.read_sql(
            query,
            get_engine(),
            params={
                "symbol_id": symbol_id,
                "start_date": start_date,
                "end_date": end_date,
            },
        )
        if not df.empty:
            df["date"] = pd.to_datetime(df["date"])
        return df
    except Exception as e:
        log(
            "❌ Error fetching daily and weekly price data for "
            f"symbol_id {symbol_id}, asset_key {asset_key}: {e}"
        )
        raise
# --------------------------------------------------------------------------
