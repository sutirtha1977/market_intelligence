# Volume and price contraction study

**Question.** When a stock's volume falls and its daily range narrows together,
does it then do better than the average stock, or than stocks showing only one
of the two?

Uses 2026 data only, from the app's existing tables and connection. It only
reads the database. Nothing here is a buy signal.

## Run

From the project root:

```bash
python -m research.volume_price_contraction study
python -m research.volume_price_contraction screen --date 2026-10-30
```

`study` writes `results/REPORT.md`, `summary.json` and one CSV per table.
`screen` lists the stocks contracting on a date, using only bars finished by
then. Options: `--timeframe`, `--window`, `--volume`, `--price`, and before the
command `--min-price`, `--min-turnover`, `--include-incomplete`.

## Files

| File | Responsibility |
|---|---|
| `config.py` | Every setting, fixed before outcomes were seen |
| `panel.py` | One query per table; adjusted, aligned arrays; completed-bar rule |
| `features.py` | Contraction and quality measurements, past bars only |
| `outcomes.py` | Forward results. The only module that reads future bars |
| `models.py` | Models A to G+, M3 to M5, and event onsets |
| `statistics.py` | Splits, intervals, rank correlations, multiple-test correction |
| `score.py` | 0-100 score, three weightings, labels |
| `study.py`, `report.py` | Run the study; write it up |
| `screen.py` | As-of-date list |

## Definitions

The **window** is the last `w` bars. The **baseline** is the `b` bars just
before it (`b` = the larger of 20 and `2w` on daily data), so quiet bars do not
dilute their own comparison. SMA-style ratios such as 5/20 are measured too.

- Volume ratio: mean volume in the window / mean in the baseline
- Range %: `(high - low) / previous close`. True range % also counts gaps
- Price contraction: true range ratio below the threshold and range ratio below 1
- Persistence: share of bars below the baseline median, the lower of volume and range
- Drift: window return / (baseline true range x sqrt(w))
- Selling pressure: change in the share of volume traded on down days

**Models.** A is volume only and B is price only; they exclude C (both), so the
comparison is clean. D adds low drift and held support, E return above Nifty 50,
F a falling share of selling volume, G weekly contraction, G+ monthly as well.
M3 needs volume to fall faster than range, M4 four negative slopes, M5 60% of
bars quiet, M5s strictly falling bars. The added conditions are not tuned.

**Weekly bars** are built Monday to Friday from daily prices. The stored weekly
bars start on different weekdays for different stocks, because Yahoo starts its
weeks on the weekday of the requested start date.

**Universe at each date.** At least 90% of bars traded, price of ₹20 or more,
median turnover of ₹1 crore a day, and no one-bar move above 35%. Bars without
volume count as untraded, so a halted stock never looks contracted.

**Events.** Only the first bar of an episode counts.

**Outcomes.** The first close outside the window's high-low range sets the
direction. It is an expansion if price also travels one baseline true range past
the edge and finishes outside; otherwise it is a failed break.

**Excess return** is the stock's return minus the average eligible stock on the
same date, which removes market moves.

## How overfitting is limited

- Training, validation and test periods run in date order, with a gap as long as
  the horizon between them.
- Thresholds are shortlisted on training data and picked on validation data. The
  starting values from the brief are always reported untouched as well.
- A monthly walk-forward repeats the choice using earlier data only.
- Intervals treat each 10-day block as one observation, not each event.
- The verdict rule is fixed in `study.py`: C must beat the average stock, A and B
  on test data, and stay positive in the walk-forward.

On 100 simulated markets with no edge (fat tails, sector moves, clustered
volatility), the verdict was never "supported". Model C's 95% interval sat wholly
above zero in 4 to 6% of them, against 2.5% in theory, so treat a borderline
interval with caution. A planted edge is detected (see the tests).

## Score and labels

Seven components, each a 0-100 percentile among eligible stocks that day: volume,
range, true range, persistence, selling pressure, relative strength, stability.
The study compares equal, evidence-based and fitted weights on test data. The
screen uses equal weights and shows every component. Labels describe the state of
the stock; "Possible Distribution" and "Downward Price Drift" take priority.

## Limits

- One year is one market. The daily test period holds about five independent
  10-day periods, so only a large effect can be confirmed.
- Weekly and monthly 2026 data are too short to validate. They are described
  only, and longer windows are skipped.
- Stocks removed from the symbol table are missing, which flatters results.
- The stored RS measurement was calculated by the app with pre-2026 history. No
  model or score uses it.
- Entry is at the signal bar's close; costs and slippage are ignored.
- A market-cap filter is not offered: the stored figure is today's, so using it
  on past dates would leak future information.
