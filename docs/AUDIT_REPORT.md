# Audit and modernization report

24 December 2026. Baseline: commit `fe8cbb0`.

## How this was verified

The work was developed and measured against a throwaway PostgreSQL 16 database,
using the real `symbols_master.xlsx` and **synthetic prices**: 1,000 India
equities with 1,500 daily bars each, 61 NSE indices with 3,000, and smaller sets
for the other markets. The original and refactored code ran from the same
snapshot. The live database was never connected to, so timings on it will differ.

After the full pipeline, all 1,871,000 India equity indicator rows, 228,140
index prices, 228,140 index indicators, 172,620 SRT rows, 527 stored signals and
22 scanner CSV files were **byte-identical** between old and new code. The one
stored difference is VIX: four warm-up values are now `NULL` instead of `NaN`.

## Decisions for you

These affect which signals appear, so they were left as they are.

1. **`signal_obv_sma_13` holds the 21-period average.**
   `scanner_data_columns.py` selects `i.obv_sma_21 AS signal_obv_sma_13`. It
   dates from 23 December, before the 13-period column existed. Weekly long and
   Momentum both filter on it, and their code comments say 13. Changing `21` to
   `13` on that line fixes it.
2. **Strategy I cannot run.** It filters on `ce_direction` and `ce_long_stop`,
   which were removed from the indicators on 24 December. The old page showed
   "no signals" and deleted the previous CSV. It now says why it is unavailable.
   Restore the Chandelier columns or redefine the strategy. The Chandelier Buy
   scanner, which no page links to, has the same problem.
3. **The first week of each year is missed.** Weekly long and Futures short load
   one calendar year at a time, so early January has no previous week to compare
   with. Loading a few extra weeks fixes it and would add signals.
4. **Futures short and SMA 200.** The code requires the close to be *above* SMA
   200, while its comment says below. The code was kept.

The old scanner page also listed rules that the code does not apply, such as
relative strength for Momentum and market cap for Weekly long. The page now
lists what the code does.

## A. Architecture

**Before.** The layering was sound (pages, services, database), but each page
carried its own CSS and HTML, four price-reading functions disagreed on which
close to use, and there were two scanner runners, two chart implementations and
three admin frameworks.

**Problems found**

| Problem | Effect |
| --- | --- |
| Signals page closed pooled connections instead of returning them | Page fails with "connection pool exhausted" on the 11th load. Reproduced. |
| Services logged errors and returned normally | Failed refreshes were reported as successful |
| A failed Yahoo batch rolled back the whole timeframe | Earlier batches were lost but reported as saved |
| A timed-out NSE download was skipped | A permanent gap, because the next run resumes after the newest date |
| Refresh Symbols clears all prices, indicators and profiles | One unconfirmed click, described only as "refresh the symbol list" |
| Symbol page candles mixed adjusted close with raw open/high/low | Wrong candles after dividends and splits |
| Missing months counted as 0% returns | Skewed averages and win rates in the yearly view |
| Chart range buttons counted weekly bars on every timeframe | "1Y" on a daily chart showed 52 days |
| Relative-strength benchmark was "any Nifty index" | The result depended on row order. It is now Nifty 50, by name |
| Database password in source | See Security |

All are fixed.

**After.** One implementation each of price history, chart, scan runner, scan
page, admin operation, market session, bulk write and design system. The README
describes the layers and conventions.

## B. Code quality

- Application Python went from 20,071 lines (23,070 with the ` copy` files) to
  8,657, plus 867 lines of tests.
- Removed nine unreferenced ` copy` snapshots, commented-out implementations,
  unused chart and symbol lookups, and three style modules. All remain in Git.
- The lint configuration in `pyproject.toml` passes with no findings.

## C. Database

| Operation | Before | After | Statements before | after |
| --- | ---: | ---: | ---: | ---: |
| Weekly and monthly bars (61 indices) | 49.2 s | 1.7 s | 45,585 | 9 |
| Index SRT | 47.2 s | 2.5 s | 172,685 | 14 |
| Relative strength (1,000 equities) | 365.1 s | 32.7 s | 1,457,025 | 62 |
| Equity indicators (1,000 equities) | 250.7 s | 92.7 s | 4,804 | 1,161 |
| Index indicators | 26.2 s | 10.2 s | 344 | 81 |
| VIX features | 0.29 s | 0.09 s | 3,009 | 13 |

- Bulk writes use `COPY` and one `INSERT ... ON CONFLICT`. Unchanged rows are not
  rewritten, so repeating a refresh changes 0 rows.
- Yahoo downloads no longer hold a transaction open while waiting for Yahoo.
- **No indexes were added.** The primary key already serves every per-symbol
  lookup. The BRIN date indexes look unhelpful, because rows are stored by symbol
  rather than by date. They were left in place; dropping them is your call.

Database queries per page:

| Page | First load, before | after | Repeat load, before | after |
| --- | ---: | ---: | ---: | ---: |
| Market overview | 6 | 5 | 0 | 0 |
| Equity overview | 5 | 2 | 5 | 0 |
| NSE indices | 1 | 1 | 1 | 0 |
| Charts | 3 | 2 | 3 | 0 |
| Scanner signals | 1 | 1 | 1 | 0 |

Caches last 15 minutes and are cleared after every operation run in the app. If
another program writes to the database, a page can be up to 15 minutes behind.

## D. Interface

- One design system: tokens, one stylesheet and a small component set. All eight
  pages use it. Text colours meet WCAG AA contrast in both themes, checked by a test.
- Native grouped sidebar with active states, open by default on desktop.
- Market overview opens with a breadth tape that places every index by its SRT.
- Index tables are sortable, searchable and exportable. Scanner signals add the
  move since each signal.
- One chart everywhere. It follows the theme, and an empty placeholder pane was removed.
- Destructive operations require confirmation and say what will be deleted.
- Layouts were checked at 390, 820 and 1,440 pixels, and in dark mode at 1,440.

SRT colours differ between pages, as before: Market overview shows above 1.00 as
green, while the index table shows below 0.90 as green.

## E. Performance

- Peak memory for the full pipeline fell from 840 MB to 766 MB.
- Scanner run times are about the same (weekly 2.9 s to 2.8 s, momentum 3.5 s to
  3.5 s, futures short 1.0 s to 0.8 s). The NSE overview query is also unchanged.
- Page load time in the browser is similar, at 1 to 2 seconds. Streamlit start-up
  dominates it. The gain is on interactions, which no longer query the database.
- Sixteen unused or no longer needed packages left `requirements.txt`, including
  PySide6 (several hundred MB), pyqtgraph and matplotlib.

### Security

- The password was in `config/db_config.py` in two places and **remains in Git
  history on GitHub**. Settings now come from the environment or `.env`. Change
  the password.
- Table names are checked against an allow-list, and values are parameterized.
- Chart data can no longer break out of its script tag. News links must be http(s).
  The chart library is pinned with an integrity hash.
- The app has no login. Do not expose it beyond your own machine without one.

## F. Testing

98 automated tests pass, 0 fail. They cover calculations, look-ahead, every
scanner rule, runner failure handling, persistence, all eight pages with and
without data, and design tokens. Browser runs also covered search, paging, row
selection, scans, charts, admin operations and a stopped database.

**Not tested**

- Live downloads from Yahoo, NSE and Economic Times were blocked in the test
  environment. Parsing and failure paths were tested with sample data.
- The live database, and PostgreSQL 14 specifically.
- Importing the symbol master through the browser. It ran through the original
  code during setup, and the new import function has its own test.

## G. Files

| Change | Files |
| --- | --- |
| Added | `config/settings.py`, `.env.example`, `database/query.py`, `services/market/*`, `services/scanners/registry.py`, `services/scanners/common/scanner_query.py`, `core/components.py`, `core/theme.css`, `core/assets/*`, `operations/common/*`, `operations/ops_admin/operation_panel.py`, `operations/ops_symbols/profile_format.py`, `tests/*`, `pyproject.toml`, `requirements-dev.txt` |
| Rewritten | `app.py`, `core/navigation.py`, `core/tokens.py`, every page under `operations/`, NSE, Yahoo, symbol and signal services, scanner runner and store |
| Renamed | `services/common/utility_service.py` to `holiday_service.py` |
| Removed | Nine ` copy` files, `core/styles.py`, `core/widgets.py`, `core/ui_helpers.py`, `services/chart/*`, `services/common/cleanup_service.py`, `services/equity/yahoo/yahoo_data_service.py`, `services/strategy/common/strategy_runner.py`, `operations/ops_scanners/signal_chart.py` |

## H. Recommended next

1. Settle the four decisions at the top.
2. Decide what happens to stored signals when a rule changes. Runs add and update
   signals but never remove ones that no longer qualify.
3. Fetch indicators incrementally. EMA and RSI are recursive, so this needs saved state.
4. Schedule the daily update outside Streamlit, so it does not depend on an open page.
5. For a refresh from a recent start date, calculate the first bar's change from the
   stored previous close. It is currently stored as 0%.
6. Schedule database backups before using Import symbol master.
