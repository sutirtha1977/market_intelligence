"""Read-only export of the figures for the Market View mockup.

Run from the project root:  .venv/bin/python research/market_view_snapshot.py
It only reads the database, fetches the app's own news feed, and writes
research/market_view_snapshot.json. No credentials are written.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from psycopg2 import sql  # noqa: E402

from config.db_config import asset_tables  # noqa: E402
from database.query import read_cursor  # noqa: E402
from services.common.news_service import fetch_news  # noqa: E402

GROUPS = {
    "nse_india_index": ["India VIX", "Nifty 50", "Nifty Bank", "Nifty Fin Service", "NIFTY MID SELECT"],
    "yahoo_forex": ["USDINR=X"],
    "yahoo_commodity": ["BZ=F", "GC=F", "SI=F"],
    "yahoo_crypto": ["BTC-USD", "ETH-USD"],
    "yahoo_global_index": ["^DJI", "^NDX", "^GSPC", "^N225", "^HSI", "^GDAXI"],
}


def main() -> None:
    result = {"read_at": datetime.now().astimezone().isoformat(timespec="minutes"),
              "columns": {}, "instruments": {}, "news": []}
    with read_cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        for asset, symbols in GROUPS.items():
            tables = asset_tables(asset)
            for table in (tables["symbol"], tables["price"]):
                cur.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = %s ORDER BY ordinal_position", (table,))
                result["columns"][table] = [row[0] for row in cur.fetchall()]
            query = sql.SQL(
                "SELECT s.name, p.date, p.close FROM {} s JOIN {} p ON p.symbol_id = s.symbol_id "
                "WHERE UPPER(TRIM(s.symbol)) = UPPER(%s) AND p.timeframe = '1d' AND p.close > 0 "
                "ORDER BY p.date DESC LIMIT 30"
            ).format(sql.Identifier(tables["symbol"]), sql.Identifier(tables["price"]))
            for symbol in symbols:
                cur.execute(query, (symbol,))
                rows = cur.fetchall()
                result["instruments"][symbol] = {
                    "name": rows[0][0] if rows else None,
                    "history": [[str(day), float(close)] for _, day, close in reversed(rows)],
                }
    with read_cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute(
            "SELECT holiday_date, holiday_name FROM nse_holidays "
            "WHERE holiday_date >= (now() AT TIME ZONE 'Asia/Kolkata')::date "
            "ORDER BY holiday_date LIMIT 1")
        rows = cur.fetchall()
        cur.execute(
            "SELECT r.date, r.srt FROM nse_india_index_srt r "
            "JOIN nse_india_index_symbols s ON s.symbol_id = r.index_id "
            "WHERE UPPER(TRIM(s.symbol)) = UPPER('Nifty 50') AND r.timeframe = '1d' "
            "ORDER BY r.date DESC LIMIT 1")
        latest = cur.fetchone()
        result["nifty50_srt"] = {"date": str(latest[0]), "srt": float(latest[1])} if latest else None
        cur.execute(
            "SELECT s.exchange, s.name, b.date, b.close, "
            "(SELECT p.close FROM nse_india_index_price p WHERE p.symbol_id = s.symbol_id "
            " AND p.timeframe = '1d' AND p.close > 0 AND p.date < b.date "
            " ORDER BY p.date DESC LIMIT 1) "
            "FROM nse_india_index_symbols s CROSS JOIN LATERAL ("
            " SELECT date, close FROM nse_india_index_price WHERE symbol_id = s.symbol_id "
            " AND timeframe = '1d' AND close > 0 ORDER BY date DESC LIMIT 1) b "
            "WHERE s.exchange IN ('Broad Market Index', 'Sectoral Index') AND s.is_active")
        result["movers"] = [
            {"exchange": ex, "name": name, "date": str(day), "close": float(close),
             "previous": float(prev)}
            for ex, name, day, close, prev in cur.fetchall() if prev]
        result["holiday"] = {"date": str(rows[0][0]), "name": rows[0][1]} if rows else None
    try:
        news = fetch_news("Markets", limit=8)
        result["news"] = [
            {"title": row.title, "link": row.link,
             "published": None if str(row.published_dt) == "NaT" else row.published_dt.isoformat()}
            for row in news.itertuples(index=False)
        ]
    except Exception as exc:  # the prices are still useful without headlines
        print(f"News feed unavailable: {exc}")

    out = ROOT / "research" / "market_view_snapshot.json"
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    missing = [s for s, item in result["instruments"].items() if not item["history"]]
    print(f"Wrote {out}")
    print("No daily prices for: " + ", ".join(missing) if missing else "All 17 instruments found.")


if __name__ == "__main__":
    main()
