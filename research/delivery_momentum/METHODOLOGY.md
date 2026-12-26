# Delivery % after above-average volume: methodology

Run from the project root: `.venv/bin/python -m research.delivery_momentum`.
The database is only read; outputs go to `results/` (git-ignored).

## Data
`yahoo_india_equity_price` (`timeframe = '1d'`, from 1 January 2021) and
`yahoo_india_equity_symbols`, joined on `symbol_id`.

## Qualifying day (all known at that day's close)
- Traded bar on a market session (at least half the usual number of stocks traded).
- `close > 100`.
- `ttl_trd_qnty` greater than the average of the stock's previous 20 traded bars.
- `0 < deliv_per <= 100`. NSE leaves it blank for trade-for-trade series, so those drop out.
The first 20 bars of 2021 per stock only build the average.

## Outcomes
- Entry: open of the next market session, since delivery % is published after the close.
- Exit: close of the n-th session after the signal day, n = 1, 3, 5, 10, 20.
- Max gain / max fall: highest high and lowest low from entry to exit, against entry.
- Missing exit bar, or a one-bar move above 35% inside the period: that horizon is left out.

## Choosing the range (fixed before any result was seen)
- Candidates: every range with edges on multiples of 5, with at least 2,000 observations
  and 200 symbols in 2021-2023.
- Rank: share of (year, horizon) cells beating the same-date average of qualifying days,
  then the average extra return over the five horizons. 2021-2023 only, ending 20 sessions
  early so no outcome reaches 2024.
- Confirmation on 2024 onwards: beats the average on at least 4 of 5 horizons, the 95%
  range of the 10-day edge (monthly resampling) is above zero, and the average 10-day
  return exceeds the assumed 0.25% cost.

Other tables use all years and are descriptive: picking the best row from them is
hindsight.
