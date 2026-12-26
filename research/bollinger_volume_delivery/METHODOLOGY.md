# Bollinger breakout + volume + delivery: methodology

Question: after such a day, is the close 1 to 4 sessions later higher than the
Signal Day close more often than for the average stock on the same dates?

Run: `.venv/bin/python -m research.bollinger_volume_delivery` (from the project
root). Outputs go to `results/` (git-ignored). The database is only read.

## Data

| Table | Columns used | Link |
| --- | --- | --- |
| `yahoo_india_equity_symbols` | `symbol_id`, `symbol` | primary key `symbol_id` |
| `yahoo_india_equity_price` | `open`, `high`, `low`, `close`, `volume`, `deliv_per`, `deliv_qty`, `ttl_trd_qnty` | key `(symbol_id, timeframe, date)` |
| `yahoo_india_equity_indicators` | `bb_upper` | same key as price |

Only `timeframe = '1d'`. `bb_upper` is SMA 20 + 2 standard deviations of the raw
`close`, so `close` (not `adj_close`) is compared with it and used for outcomes.

## Signal

All on the same stock, on Signal Day T:

1. `close > bb_upper`
2. `volume` greater than on the previous market session
3. `deliv_per` greater than on the previous market session

Equal values do not qualify. A zero or missing band, volume or delivery % makes
the day untestable. One signal at most per ticker and date. Consecutive signal
days each count, as the rule defines them.

A market session is a date on which at least half the usual number of stocks
traded (median of the preceding 60 dates). This drops stray holiday rows. If a
stock has no bar on the previous session, the day is not tested.

No look-ahead: `signals.py` uses only data up to T. Later bars are read only in
`outcomes.py`. Delivery % for T is published after that day's close.

## Outcomes

For n = 1, 2, 3, 4: `close(T+n) > close(T)`, where T+n is the n-th market session
after T. Each is compared with the Signal Day close only. Unchanged counts as not
higher. A horizon is excluded, and counted, when the session is not yet in the
data (`not_yet`) or the stock did not trade that day (`no_bar`). Each horizon
uses every signal that has that horizon. "Overall" is all signal-horizon pairs
pooled, plus a view of the signals that have all four.

## Comparison and pass rule (fixed before any result was seen)

- Baseline: all stock-days with complete inputs, on the same dates, weighted by
  the number of signals on each date.
- Ranges: 5,000 resamples of whole calendar months, because signals on nearby
  days are not independent. Widened for the four horizons (95% overall).
- Pass: on at least one horizon the whole range of the higher-close edge is above
  zero and the average extra return is above 0.25%, an assumed round-trip cost.

## Checks

The run stops on duplicate price rows or signals. It reports bad OHLC, zero
volume, moves above 35% (with results that leave those signals out), stored bands
that differ from a recalculation, and delivery % that disagrees with quantities.
The year, symbol and comparison tables are descriptive and carry no range.
