# Bollinger breakout + volume + delivery: findings

Live database, run 26 Dec 2026 (IST). 35,145 signals, 2,357 stocks, Oct 2019 to Dec 2026.

**Conclusion: do not build this as a buy-at-next-open scanner.** The pattern beats the average
stock from the Signal Day close, but that gain is in the overnight gap, before delivery % lets
anyone act.

| Horizon | Higher than signal close | Same-date all stocks | Avg return from signal close | Avg return from next open |
| --- | --- | --- | --- | --- |
| T+1 | 18,205 / 35,099 (51.87%) | 48.07% | +0.81% | -0.35% |
| T+2 | 17,541 / 35,069 (50.02%) | 48.89% | +1.03% | -0.14% |
| T+3 | 17,477 / 35,054 (49.86%) | 49.05% | +1.14% | -0.03% |
| T+4 | 17,353 / 35,028 (49.54%) | 49.24% | +1.21% | +0.04% |

- Pooled over the four horizons: 70,576 / 140,250 (50.32%) higher.
- Next open is above the signal close 73% of the time (mean gap +1.18%, median +0.61%).
- From the next open, the average T+1 return is negative in every year 2019 to 2026.
- The pre-set pass rule passed T+1 and T+2, but it measured from the signal close, which is
  not normally tradeable. Treat that PASS as not actionable.
- Returns are before costs (assumed 0.25% round trip). Delisted stocks are missing.
- Row-by-row recheck of `results/signals.csv`: no duplicates, no rule violations, counts match.

Untested idea: act near the close on price and volume alone, using values known before 15:30.
