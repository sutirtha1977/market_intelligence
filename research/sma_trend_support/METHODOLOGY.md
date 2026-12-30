# SMA trend support in NIFTY 200 stocks: method

Written on 30 Dec 2026, before any bounce rate was calculated.

## Question
Does each stock have its own weekly or monthly SMA that holds as support through long uptrends, and does the
SMA picked from past data keep working on later data?

## Data
- Members: the 200 names in NSE's file on 30 Dec 2026. They are today's survivors, so every historical return and
  bounce rate here is better than an investor at the time would have got.
- Yahoo Finance daily, weekly and monthly history, maximum available. Bars are built from daily prices (complete
  Monday-Friday weeks and calendar months) because daily errors can be cleaned first.
- Adjusted for splits, bonuses and demergers, not dividends. Returns use dividend-adjusted prices.

## Definitions (same for every stock, period and timeframe)
SMA periods: 10, 20, 30, 40, 50, 75, 100, 120, 150 bars. ATR = average true range of 14 bars.
- **Trend starts**: a close above a rising SMA (higher than max(1, n/10) bars ago).
- **Established**: once a close is 1.5 ATR or more above the SMA. Only established trends count.
- **Touch**: after a close 1.5 ATR above the SMA, a bar's low comes within 0.25 ATR of it (or below).
- **Bounce**: after the touch, a later close is again 1.5 ATR above the SMA before any breakdown.
- **Breakdown**: a close more than 0.5 ATR below the SMA. The trend ends.

## Chance level
A trending price bounces off any line sometimes. Each stock's bars are shuffled in blocks (8 weeks or 3 months)
within each era, which keeps its growth and volatility but destroys any memory of an SMA. The bounce rate in 200
shuffles is that stock's chance level for that SMA. "Excess" = actual minus chance.

## Split
- Selection: start of data to 31 Dec 2016 (touches must also be resolved by then).
- Test: touches from 1 Jan 2017. Looked at once with these rules.
- Walk-forward check: the choice is remade every year-end from 2012 using only earlier data.

## Choice per stock
Highest excess, shrunk towards zero: (bounces - chance x touches) / (touches + 10). At least 5 resolved touches on
weekly bars or 3 on monthly bars; otherwise "insufficient evidence".
The common SMA is the one with the highest pooled excess across all stocks in the selection era.

## Pass rule
Stock-specific SMAs hold up on a timeframe only if, in the test era, (a) their excess is above zero and (b) it beats
the common SMA, both with a 97.5% interval (two timeframes tried) that excludes zero. Intervals resample
calendar quarters, because touches cluster in market falls.

## Supporting checks
- Persistence: does a stock's ranking of SMAs before 2017 predict its ranking after?
- Do stocks, or sectors, differ in bounce rate by more than sampling noise?
- Placebo lines: the same SMA moved up or down by 1 to 3 ATR. If the SMA itself matters, the excess peaks at zero shift.

## Strategy test (2017 onwards)
Buy at the next bar's open after a touch bar that closes at or above the SMA; sell at the next open after a breakdown.
Costs 0.25% each side. Up to 20 equal positions; if signals exceed slots the pick is random, averaged over many runs.
Idle cash earns nothing. Compared with: equal-weight holding of the same stocks, and the same trend rule without
waiting for a pullback. Tax is not included.

## Result
Neither timeframe passed. Excess of the chosen SMAs was +14.2 points (weekly) and +15.2 (monthly) in the selection
era, then -2.5 and +0.1 in the test era. Six sets of touch and breakdown definitions agree.

Two additions were made after the first results: the common-SMA strategy was repeated on 2007-2016, and the main test
was repeated with other definitions. Neither changed the rules above.

## Running it
From the repository root, in order: `python -m research.sma_trend_support.<name>` for `download`, `measure`,
`analyse`, `trends`, `backtest`, `robust`, `current`, `export`. Place NSE's `ind_nifty200list.csv` at
`data/nifty200_members.csv` first. `data/` and `results/` are git-ignored.
