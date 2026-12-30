# How support, resistance and the 20-day SMA break: method

Written on 30 Dec 2026, before any break was counted.

## Questions
1. When a level breaks, how often is it by a gap or a "super candle", and is that more often than on days when the
   same kind of stock moved just as far on the same date without breaking a level?
2. Do gap and super-candle breaks hold and follow through better than ordinary breaks?

## Data
Cleaned daily prices of today's NIFTY 200 members from `research/sma_trend_support` (Yahoo, adjusted for splits,
bonuses and demergers), 2005 to 28 Dec 2026. No database access. These are survivors, so upward results are flattered.
Left out: the first 120 bars of a stock; 20 sessions after any split, bonus or price repair (volume may not match);
20-day average turnover under Rs 1 crore; one-day moves above 35%; missing volume; special sessions (28 Jul 2005,
18 May 2009, 18 Mar 2025, and any date whose median volume is under 35% of normal, such as Diwali trading).

## Definitions (everything on the right-hand side is known before the open, except the day's own candle)
ATR = average true range of the previous 20 sessions, as a share of price.
- **20 SMA break**: the last 10 closes were all on one side of their SMA; today closes on the other side. The level is
  the average of the previous 19 closes, which is exactly the price today's close must cross.
- **Support / resistance break**: two swing lows (highs), each the extreme of 5 bars either side, at least 10 sessions
  apart and within 0.5 ATR of each other, no close beyond them since the first, first one at most 120 sessions old.
  A swing counts only once its 5 later bars are finished. The break is the first close beyond both.
- **55-day high / low break**: first close beyond the previous 55 sessions' high (low) in 10 sessions.
- **Gap**: opens 0.5 ATR or more from the previous close, in the break direction.
- **Super candle**: body of 1 ATR or more in the break direction, on volume at least 2x the previous 20-day average.
- **Ordinary**: neither.

## Fair comparison for question 1
A break needs a move, so large candles are over-represented among breaks for mechanical reasons. Each break is compared
with stocks that, on the same date, moved the same distance in the same direction (bins of 0.25 ATR) without breaking any
of the three levels. Breaks with no such stock are dropped and counted.
Placebo: the same SMA rule on lines 1 and 2 ATR above and below the SMA. If the SMA matters, it must beat them.

## Question 2 measures
- Follow-through: return in the break direction from the next open to the close 10 sessions after the break (5 and 20
  as support), dividends included, minus the average eligible stock over the same dates.
- Hold: no close back across the level in 10 sessions. Compared at equal closing distance beyond the level
  (0.25 ATR bins, same quarter), because a break that closes further away holds longer by arithmetic.
- The same candle type on days with no break, to see whether the level adds anything to the candle.

## Pass rules
Eras: 2005-2016 and 2017-2026. Intervals resample calendar quarters. Six level-directions x two break types = 12 tests
for each question, so the interval is 99.6%.
1. "More often than chance": matched excess above zero in both eras, with the 2017-2026 interval excluding zero.
2. "Better breaks": 10-day market-adjusted return above ordinary breaks in both eras, 2017-2026 interval excluding zero,
   and a gain of at least 0.5% (assumed cost of a round trip).

## Result
1. Gaps are not more common at any level than on equal-sized moves without a break. Super candles are more common at
   resistance breaks and 55-day highs (both pass), and at 55-day lows (passes, but not when controls are equally
   stretched from the 20 SMA). They are not more common at 20 SMA breaks.
2. No level, direction or candle type passed. "Either type" was also calculated, outside the 12 tests: for 20 SMA
   breakdowns it beat ordinary breaks by 0.72 and 0.60 points, but the same candles without a break did as well.

`robust.py` (other thresholds, stricter matches, hindsight) was added after the first results. It changed no rule.

## Running it
From the repository root, after `research.sma_trend_support` has been run: `python -m research.level_breaks.analyse`,
then `python -m research.level_breaks.robust`. Checks: `pytest research/level_breaks/test_breaks.py`.
