"""Follow-up read-only checks on the yahoo_india_equity tables.

Run from the project root:
    .venv/bin/python -m research.nse_leading_indicators.inspect_followup
"""

import pandas as pd

from research.nse_leading_indicators.db import TABLES, frame

P, S = TABLES["price"], TABLES["symbol"]
QUERIES = {
    "Last bar with volume, per symbol": f"""
        WITH l AS (SELECT symbol_id, max(date) FILTER (WHERE volume > 0) t, max(date) m
                   FROM {P} WHERE timeframe='1d' GROUP BY 1)
        SELECT count(*) symbols, count(*) FILTER (WHERE t IS NULL) never_traded,
               count(*) FILTER (WHERE t < DATE '2026-12-24' - 60) last_trade_over_60d_ago,
               count(*) FILTER (WHERE m < DATE '2026-12-24') no_bar_on_last_date, min(m) earliest_last_bar FROM l""",
    "Symbols whose last traded bar is over 60 days old": f"""
        SELECT s.symbol, max(p.date) FILTER (WHERE volume > 0) last_trade, max(p.date) last_bar
        FROM {P} p JOIN {S} s USING (symbol_id) WHERE timeframe='1d' GROUP BY 1
        HAVING max(p.date) FILTER (WHERE volume > 0) < DATE '2026-12-24' - 60 ORDER BY 2""",
    "First daily bar in 2026, by month": f"""
        SELECT date_trunc('month', f)::date AS month, count(*) symbols, min(n) min_bars, max(n) max_bars,
               count(*) FILTER (WHERE bhav > 0) with_bhavcopy
        FROM (SELECT symbol_id, min(date) f, count(*) n, count(*) FILTER (WHERE ttl_trd_qnty > 0) bhav
              FROM {P} WHERE timeframe='1d' GROUP BY 1) x WHERE f >= '2026-01-01' GROUP BY 1 ORDER BY 1""",
    "Commonest first dates in 2026": f"""
        SELECT f, count(*) symbols, string_agg(symbol, ' ' ORDER BY symbol) FILTER (WHERE r <= 8) examples
        FROM (SELECT f, symbol, row_number() OVER (PARTITION BY f ORDER BY symbol) r FROM
              (SELECT min(p.date) f, s.symbol FROM {P} p JOIN {S} s USING (symbol_id)
               WHERE timeframe='1d' GROUP BY s.symbol) a WHERE f >= '2026-01-01') b
        GROUP BY 1 ORDER BY 2 DESC LIMIT 8""",
    "Bars per symbol buckets": f"""
        SELECT count(*) FILTER (WHERE n < 60) under_60, count(*) FILTER (WHERE n BETWEEN 60 AND 239) b60_239,
               count(*) FILTER (WHERE n >= 240) at_least_240
        FROM (SELECT count(*) n FROM {P} WHERE timeframe='1d' GROUP BY symbol_id) x""",
    "Weekend daily dates": f"""
        SELECT date, trim(to_char(date, 'Day')) AS weekday, count(*) n, count(*) FILTER (WHERE volume > 0) traded
        FROM {P} WHERE timeframe='1d' AND extract(isodow FROM date) > 5 GROUP BY 1 ORDER BY 1""",
    "2025-03-18, 2026-01-15 and neighbours": f"""
        SELECT date, count(*) n, count(*) FILTER (WHERE volume > 0) traded,
               count(*) FILTER (WHERE ttl_trd_qnty > 0) bhavcopy_traded, count(*) FILTER (WHERE close <> open) moved
        FROM {P} WHERE timeframe='1d' AND (date BETWEEN '2025-03-17' AND '2025-03-19'
              OR date BETWEEN '2026-01-14' AND '2026-01-16') GROUP BY 1 ORDER BY 1""",
    "Weekly: more than one bar in a Monday-Sunday week": f"""
        SELECT count(*) symbol_weeks, count(DISTINCT symbol_id) symbols, min(w), max(w) FROM
        (SELECT symbol_id, date_trunc('week', date)::date w FROM {P} WHERE timeframe='1wk'
         GROUP BY 1, 2 HAVING count(*) > 1) x""",
    "Monthly: more than one bar in a calendar month": f"""
        SELECT count(*) symbol_months, count(DISTINCT symbol_id) symbols, min(m), max(m) FROM
        (SELECT symbol_id, date_trunc('month', date)::date m FROM {P} WHERE timeframe='1mo'
         GROUP BY 1, 2 HAVING count(*) > 1) x""",
    "adj_close at or below zero": f"""
        SELECT s.symbol, count(*) n, min(p.date), max(p.date), min(adj_close) lowest FROM {P} p
        JOIN {S} s USING (symbol_id) WHERE timeframe='1d' AND adj_close <= 0 GROUP BY 1 ORDER BY 2 DESC""",
    "First and last bhavcopy dates": f"""
        SELECT min(date), max(date), count(DISTINCT date) dates FROM {P}
        WHERE timeframe='1d' AND ttl_trd_qnty > 0""",
    "Traded but delivery blank, by year": f"""
        SELECT extract(year FROM date)::int y, count(*) bhavcopy_rows, count(*) FILTER (WHERE deliv_qty = 0) no_delivery
        FROM {P} WHERE timeframe='1d' AND ttl_trd_qnty > 0 GROUP BY 1 ORDER BY 1""",
    "Moves beyond 35% in liquid stocks, by year": f"""
        WITH d AS (SELECT symbol_id, date, close, volume, lag(close) OVER w prev,
                          avg(close * volume) OVER (PARTITION BY symbol_id ORDER BY date
                              ROWS BETWEEN 60 PRECEDING AND 1 PRECEDING) mean60
                   FROM {P} WHERE timeframe='1d' WINDOW w AS (PARTITION BY symbol_id ORDER BY date))
        SELECT extract(year FROM date)::int y, count(*) moves, count(DISTINCT symbol_id) symbols
        FROM d WHERE prev > 0 AND abs(close / prev - 1) > .35 AND mean60 >= 1e7 GROUP BY 1 ORDER BY 1""",
}

if __name__ == "__main__":
    pd.set_option("display.width", 200, "display.max_rows", 200, "display.max_colwidth", 110)
    for title, query in QUERIES.items():
        print(f"\n### {title}")
        try:
            print(frame(query).to_string(), flush=True)
        except Exception as exc:
            print("FAILED:", type(exc).__name__, str(exc)[:300], flush=True)
