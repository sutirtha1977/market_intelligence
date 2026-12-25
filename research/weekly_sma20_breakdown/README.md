# Weekly SMA 20 breakdown study

What did the next five weekly closes do after a futures stock closed below its
weekly SMA 20? Historical statistics only: no strategy and no forecast.

```bash
python -m research.weekly_sma20_breakdown
```

It only reads the database. Output goes to the git-ignored `results/` folder:
`REPORT.md`, `summary.json`, and for each source `_summary.csv`, `_by_symbol.csv`
and `_signals.csv` (signal week OHLC, both SMAs, the next five closes and classes).

## Method

- **Universe:** every `yahoo_india_equity` stock with `is_future = TRUE`, from 1999.
- **Signal:** previous weekly close at or above its SMA 20, this close below its own.
- **Class:** the close k weeks later against the signal week's low and high. A
  close exactly on either edge is within the range.
- **Percentages:** category count / valid observations at that horizon.

It runs twice:

1. **Stored** weekly bars with the stored `sma_20`.
2. **Rebuilt** Monday-to-Friday weeks from daily prices, with SMA 20 recalculated.
   Yahoo starts its weeks on the weekday of the requested start date, so stored
   bars for one stock can overlap, which distorts their SMA 20.

## Rules for the data

- Only weeks that have fully ended are used, as a signal or as an outcome.
- An outcome must be exactly k weeks later. A missing week makes that horizon
  unavailable; it is never replaced by a later week.
- Signals are excluded when the week before is missing, when bars overlap within
  the 21 bars behind the two SMAs, or when OHLC is invalid. Each count is reported.
- The first 19 weeks of a stock have no SMA 20 and give no signal.
- One row per stock and week, so there are no duplicate signals. Staying below
  the SMA is not a new signal; a close back at or above it is needed first.
- Repeat signals within five weeks are all kept, as separate breakdowns. The
  report also shows the result with overlapping windows removed.
- Prices are Yahoo's `close`, adjusted for splits but not dividends, matching how
  the app calculates `sma_20`.

## Limits

- `is_future` marks today's futures list. These companies grew large enough to be
  on it, so failed or shrunken companies are missing from the history.
- Stocks fall together, so signals are not independent. The ± margins treat each
  calendar quarter as one observation.
- A stock that has just closed below its average often closes near its weekly low,
  which makes a later close below that low easier. Compare with the "ordinary
  weeks" tables before reading meaning into the numbers.

`check.sql` is a separate plain SQL version of the main table.
