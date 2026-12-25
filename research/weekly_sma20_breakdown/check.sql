-- Plain SQL version of the main table, on the stored weekly bars. Read only.
-- It has no overlap or invalid-bar filter, so it matches the Python result
-- only when REPORT.md lists zero exclusions for those two reasons.
WITH bars AS (
    SELECT p.symbol_id, p.date, p.high, p.low, p.close, i.sma_20
    FROM yahoo_india_equity_price p
    JOIN yahoo_india_equity_symbols s USING (symbol_id)
    JOIN yahoo_india_equity_indicators i USING (symbol_id, timeframe, date)
    WHERE s.is_future = TRUE AND p.timeframe = '1wk' AND p.date >= DATE '1999-01-01'
      AND p.date + 7 <= (now() AT TIME ZONE 'Asia/Kolkata')::date  -- completed weeks
), history AS (
    SELECT *, LAG(date) OVER w AS previous_date, LAG(close) OVER w AS previous_close,
           LAG(sma_20) OVER w AS previous_sma_20
    FROM bars WINDOW w AS (PARTITION BY symbol_id ORDER BY date)
), signals AS (
    SELECT * FROM history
    WHERE sma_20 > 0 AND previous_sma_20 > 0 AND previous_date = date - 7
      AND previous_close >= previous_sma_20 AND close < sma_20
), outcomes AS (
    SELECT k AS weeks, s.high, s.low, later.close
    FROM signals s
    CROSS JOIN generate_series(1, 5) AS k
    JOIN bars later ON later.symbol_id = s.symbol_id AND later.date = s.date + 7 * k
)
SELECT weeks, COUNT(*) AS valid,
       COUNT(*) FILTER (WHERE close BETWEEN low AND high) AS within_count,
       COUNT(*) FILTER (WHERE close < low) AS below_count,
       COUNT(*) FILTER (WHERE close > high) AS above_count,
       ROUND(100.0 * COUNT(*) FILTER (WHERE close BETWEEN low AND high) / COUNT(*), 1) AS within_pct,
       ROUND(100.0 * COUNT(*) FILTER (WHERE close < low) / COUNT(*), 1) AS below_pct,
       ROUND(100.0 * COUNT(*) FILTER (WHERE close > high) / COUNT(*), 1) AS above_pct
FROM outcomes GROUP BY weeks ORDER BY weeks;
