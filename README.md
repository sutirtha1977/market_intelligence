# Market Intelligence

A Streamlit dashboard for market data, technical indicators, index breadth,
scanner signals and strategy backtests. Prices and derived data are stored in
PostgreSQL.

[Explore the repository graph on GitDiagram](https://gitdiagram.com/sutirtha1977/market_intelligence)

Signals are analytical outputs, not investment recommendations.

## Getting started

Requires Python 3.12 or newer and PostgreSQL 14 or newer.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
createdb market_intelligence
cp .env.example .env        # then fill in your PostgreSQL user and password
streamlit run app.py
```

On an empty database, open **System admin** and run, in order:

1. Database > Schema > Create or update tables
2. Database > Reference data > Import symbol master, then NSE holiday calendar
3. NSE indices > One-time setup, then Daily update > Run all steps
4. Yahoo Finance > Prices, then Indicators (technical indicators, then relative strength)
5. Daily run > Run all steps: NSE security bhavcopy (needs the Yahoo prices), NSE Futures list,
   then Company information (Yahoo Data). Run this every day.

### Configuration

Settings come from environment variables, then from `.env` (git-ignored).

| Variable | Default |
| --- | --- |
| `MI_DB_HOST` | `localhost` |
| `MI_DB_PORT` | `5432` |
| `MI_DB_NAME` | `market_intelligence` |
| `MI_DB_USER` | your operating-system user name |
| `MI_DB_PASSWORD` | none: uses `~/.pgpass` or the server's trust rules |

## Architecture

```text
app.py            page registry and startup
  core/           design tokens, stylesheet, components, navigation
  operations/     Streamlit pages; operations/common is shared by several pages
    services/     data access, calculations and external providers (no Streamlit)
      database/   connection pools, query helpers, schema
        config/   settings, table mapping, constants, logging
data/             symbol master, holiday calendar and downloaded bhavcopy files
```

Each layer imports only from the layers below it.

### Where things live

| Path | Responsibility |
| --- | --- |
| `config/settings.py` | Environment and `.env` settings. |
| `config/db_config.py` | Asset keys and the table names derived from them. `asset_tables()` rejects unknown keys. |
| `database/connection.py` | Read pool (SQLAlchemy) and write pool (psycopg2). |
| `database/query.py` | `fetch_rows`, `fetch_one`, `fetch_frame`, `upsert_frame`. |
| `database/equity/` | Table definitions. |
| `services/market/` | Market View figures, global market tables, price history, NSE session status. |
| `services/market/nse_status_service.py` | Live NSE status and FII/DII figures for Market Status, via `financeindia`. Not stored. |
| `services/market/nse_movers_service.py` | Breadth, gainers, losers, most active and 52-week lists on Market Status, via `financeindia`. Not stored. |
| `services/market/nse_surveillance_service.py` | ASM (long and short term), GSM and F&O ban lists for Surveillance & Monitoring, via `financeindia`. Not stored. |
| `services/nse/` | Index prices, SRT, VIX, constituents, futures list, security bhavcopy, index read models. |
| `services/equity/yahoo/` | Yahoo Finance price downloads. |
| `services/indicator/` | Technical indicators and relative strength. |
| `services/symbol/` | Symbol import, company profiles, directory queries. |
| `services/scanners/` | Scanner data and logic engines, shared runner, signal store. |
| `services/scanners/registry.py` | Catalogue of scanners and strategies shown in the UI, with their rules. |
| `services/strategy/` | Strategy data and logic engines; they use the scanner runner. |
| `services/signals/` | Stored signals joined with the latest bars. |
| `core/tokens.py`, `core/theme.css` | Colours and styles. |
| `core/components.py` | Page header and price tape, stat strip, empty and error states, view tabs, selection list, change and trend markers, run button. |
| `operations/common/tape.py` | Instruments shown in the header tape. |
| `operations/common/market_summary.py` | Headline cards and up/down tables for Global Markets and NSE Indices. |
| `operations/common/queries.py` | Cached reads and `clear_market_caches()`. |
| `operations/ops_global/` | Global markets page: overview, one table per market, chart. |
| `operations/common/price_chart.py`, `.html` | The one price chart used by every page. |
| `operations/common/scan_page.py` | Run settings and results list for scanners and strategies. |
| `operations/common/scan_workstation.py` | Large chart view of scan results: symbol list, studies, signal data. |
| `operations/ops_admin/operation_panel.py` | Operation rows, progress, confirmation and run history. |

## Conventions

**Reading.** Use the helpers in `database/query.py`. They always return the
connection to its pool. Never call `.close()` on a pooled connection. Select
only the columns you need, and pass values as parameters.

**Writing.** Use `upsert_frame()` inside `get_db_connection_cm()`. It bulk loads
with `COPY` and leaves unchanged rows alone, so repeating a refresh is cheap.
Do not insert row by row.

**Failures.** Services raise. Do not log an error and return an empty result:
the UI would show it as success or as "no signals".

**Caching.** Pages read through `operations/common/queries.py`. Any operation
that writes must call `clear_market_caches()`; `operation_panel` and
`scan_page` already do.

**Styling.** Use the components and `--mi-*` variables. Do not put colours or
`<style>` blocks in pages. `core/tokens.py` and `.streamlit/config.toml` hold
the same colours; a test checks that they agree. Tables written as HTML use the
`.mi-table` class. Pass `tape=False` to an `AppPage` to leave the price tape off
its header.

### Adding a scanner

1. Create `services/scanners/<name>/` with a data engine (SQL), a logic engine
   (named filters) and an entry engine that calls `run_scanner()`.
2. Add a `ScanDefinition` to `services/scanners/registry.py`. List the rules
   exactly as the engines implement them.
3. Add a passing row and one breaking value per rule to `tests/test_scanners.py`.

### NSE security bhavcopy

`services/nse/nse_bhavcopy_service.py` keeps NSE's daily files in
`data/nse_sec_bhavdata/` (git-ignored) and copies five columns into
`yahoo_india_equity_price`: `ttl_trd_qnty`, `turnover_lacs`, `no_of_trades`,
`deliv_qty` and `deliv_per`.

- Importing the symbol master clears India equity prices, so it deletes these
  files too. The next update downloads everything again from September 2019.
- Only existing daily (`1d`) rows are updated. Weekly and monthly rows, and all
  other markets, keep 0.
- Each symbol uses its ordinary share series: EQ, BE, BZ, SM, ST or SZ.
- 0 can mean "not available", because NSE leaves some delivery figures blank.
- Quantities are as traded. Yahoo's `volume` is adjusted for later splits, so the
  two differ before a split.
- Files use the NSE symbol in force on their date, so a company that changed its
  symbol has no data from before the change.

## Tests

```bash
pip install -r requirements-dev.txt
ruff check .
pytest                                            # skips database tests
createdb market_intelligence_test
MI_DB_NAME=market_intelligence_test pytest        # everything
```

Database tests drop and truncate tables, so they run only when the database
name contains `test`.

## Known limitations

See `docs/AUDIT_REPORT.md` for details and recommendations.

- Strategy I compares delivery figures, which exist for India equity only, from
  October 2019.
- `signal_obv_sma_13` currently carries the 21-period average.
- Scans read one calendar year at a time, so Weekly long and Futures short
  cannot compare the first week of a year with the week before it.

`test_script.py`, `notepad.md` and `weekly_buy.md` are working notes and are not
used by the app.
