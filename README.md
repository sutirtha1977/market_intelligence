# Market Intelligence

A Python and Streamlit market-intelligence dashboard for market data, technical
indicators, index and symbol views, scanner signals, strategies, and operational
workflows. PostgreSQL is used for persisted market data and application records.

## Repository graph

[Explore the repository graph on GitDiagram](https://gitdiagram.com/sutirtha1977/market_intelligence)

## Architecture at a glance

```text
app.py ──> core/ (shared UI) and operations/ (Streamlit pages)
operations/ ──> services/ (reusable data access and calculations)
services/ ──> database/ (PostgreSQL access and schema)
config/ ──> shared settings used across the application
data/ ──> local reference inputs
```

UI rendering belongs in `operations/`; reusable data access and calculations
belong in `services/`; database connection and schema code belong in `database/`.

## Getting started

1. Create and activate a Python virtual environment.
2. Install the pinned dependencies with `pip install -r requirements.txt`.
3. Configure PostgreSQL access using the project's database configuration.
4. Start the dashboard with `streamlit run app.py`.

The dashboard's operational actions may fetch external market data or write to
PostgreSQL. Configure credentials securely for your environment, and review an
operation before running it against a live database. Market signals are
analytical outputs, not investment recommendations.

## File inventory

Descriptions below cover all 104 tracked files present when this guide was
written, plus this new README. Files with `copy` in their names are retained
alternate snapshots; the app's normal routes use the files without that suffix.

### Root and project configuration

| File | Description |
| --- | --- |
| `README.md` | Project overview, startup notes, architecture, and this file inventory. |
| `.gitignore` | Git ignore rules. |
| `.streamlit/config.toml` | Streamlit theme and page layout configuration. |
| `AGENTS.md` | Repository guidance for development agents. |
| `app.py` | Streamlit entry point, session initialization, page routing, and shared shell. |
| `requirements.txt` | Pinned Python runtime dependencies. |
| `git_push.sh` | Git push helper script. |
| `notepad.md` | Project scratch notes. |
| `test_script.py` | Standalone Yahoo Finance ownership-statistics experiment. |
| `weekly_buy.md` | Notes describing weekly breakout and pullback buy scenarios. |

### Agent and assistant configuration

| File | Description |
| --- | --- |
| `.agents/skills/developing-with-streamlit` | Project link to the Streamlit development skill. |
| `.agents/skills/market-data-pipeline/SKILL.md` | Guidance for market-data ingestion and persistence changes. |
| `.agents/skills/scanner-strategy-development/SKILL.md` | Guidance for scanner and strategy development. |
| `.claude/skills/developing-with-streamlit` | Assistant-specific link to the Streamlit development skill. |
| `.github/agents/market-data-engineer.agent.md` | Custom market-data engineering agent instructions. |
| `.github/agents/scanner-researcher.agent.md` | Custom scanner and strategy research agent instructions. |

### `config/`

| File | Description |
| --- | --- |
| `config/constants.py` | Market-data frequencies, NSE endpoints, and request headers. |
| `config/db_config.py` | Database connection settings, asset types, and table mappings. |
| `config/logger.py` | Application logging and log-clearing helpers. |
| `config/paths.py` | Project data paths and required directory initialization. |

### `core/`

| File | Description |
| --- | --- |
| `core/navigation.py` | Shared navigation rendering, labels, badges, and routing helpers. |
| `core/styles.py` | Shared color tokens, CSS-token resolution, and accent helpers. |
| `core/tokens.py` | Theme and design-token definitions. |
| `core/ui_helpers.py` | Shared action buttons, operation feedback, messages, and HTML helpers. |
| `core/widgets.py` | Reusable Streamlit widget styling and navigation style builders. |

### `data/`

| File | Description |
| --- | --- |
| `data/nse_holiday_lists.csv` | NSE holiday reference data. |
| `data/symbols_master.xlsx` | Spreadsheet-based symbol master input. |

### `database/`

| File | Description |
| --- | --- |
| `database/connection.py` | PostgreSQL read/write pools and transaction-safe connection helpers. |
| `database/create_equity_database.py` | Creates the equity database schema and tables. |
| `database/equity/currency.py` | Currency reference table operations. |
| `database/equity/drop_tables.py` | Database table-removal helpers. |
| `database/equity/indicators.py` | Technical-indicator table definitions and persistence. |
| `database/equity/nse_tables.py` | NSE index and related table definitions. |
| `database/equity/price.py` | Price-history table definitions and creation. |
| `database/equity/scanner.py` | Scanner signal table definitions and persistence. |
| `database/equity/scanner copy.py` | Alternate snapshot of scanner database code. |
| `database/equity/symbols.py` | Symbol table definitions and persistence. |
| `database/equity/symbols_info.py` | Symbol information table definitions and persistence. |
| `database/equity/vix.py` | India VIX table definitions and persistence. |

### `operations/`

Streamlit page and workflow code. `app.py` routes to these modules.

| File | Description |
| --- | --- |
| `operations/home_dashboard/home_view.py` | Home dashboard page composition. |
| `operations/home_dashboard/home_ops/market_ops.py` | Market summary and market-status UI. |
| `operations/home_dashboard/home_ops/news_ops.py` | News section UI and data loading. |
| `operations/home_dashboard/home_ops/srt_ops.py` | SRT market section UI. |
| `operations/home_dashboard copy/home_view.py` | Alternate snapshot of the home page. |
| `operations/home_dashboard copy/home_ops/market_ops.py` | Alternate snapshot of the market section. |
| `operations/home_dashboard copy/home_ops/news_ops.py` | Alternate snapshot of the news section. |
| `operations/home_dashboard copy/home_ops/srt_ops.py` | Alternate snapshot of the SRT section. |
| `operations/ops_admin/admin_ops.py` | Admin navigation for Yahoo, NSE, and database workflows. |
| `operations/ops_admin/yahoo_ops.py` | Yahoo Finance price, indicator, and relative-strength workflows. |
| `operations/ops_admin/yahoo_ops copy.py` | Alternate snapshot of Yahoo Finance operations. |
| `operations/ops_admin/nse_ops.py` | NSE index data maintenance and setup workflows. |
| `operations/ops_admin/nse_ops copy.py` | Alternate snapshot of NSE operations. |
| `operations/ops_admin/database_ops.py` | Database setup and reference-data maintenance UI. |
| `operations/ops_admin/database_ops copy.py` | Alternate snapshot of database operations. |
| `operations/ops_charts/README.md` | TradingView-style chart feature notes and usage overview. |
| `operations/ops_charts/chart_ops.py` | Interactive chart page and chart-data presentation. |
| `operations/ops_nse/nse_ops.py` | NSE index overview page routing. |
| `operations/ops_nse/index_view.py` | NSE index overview display. |
| `operations/ops_nse/indicators_view.py` | NSE index indicator display. |
| `operations/ops_nse/yearly_view.py` | Year-by-year index performance heatmap. |
| `operations/ops_scanners/scanner_ops.py` | Scanner selection, execution, and signal display. |
| `operations/ops_scanners/scanner_ops copy.py` | Alternate snapshot of the scanner page. |
| `operations/ops_scanners/signal_chart.py` | Scanner signal price-chart and summary helpers. |
| `operations/ops_signals/signals_ops.py` | Stored scanner signal browsing and display. |
| `operations/ops_strategy/strategy_ops.py` | Strategy execution and strategy signal display. |
| `operations/ops_symbols/symbols_ops.py` | Symbol directory, details, and price-chart UI. |

### `services/`

Reusable data access, calculations, and business logic used by operations.

| File | Description |
| --- | --- |
| `services/chart/chart_data_service.py` | Loads and prepares persisted price and indicator data for charts. |
| `services/chart/symbol_loader.py` | Symbol lookup and loading helpers for chart workflows. |
| `services/common/cleanup_service.py` | Shared cleanup and maintenance operations. |
| `services/common/news_service.py` | News retrieval and processing. |
| `services/common/utility_service.py` | Shared utility and reference-data services. |
| `services/common/validation_service.py` | Shared market-data and input validation. |
| `services/equity/yahoo/yahoo_data_service.py` | Yahoo Finance source-data retrieval and normalization. |
| `services/equity/yahoo/yahoo_service.py` | Yahoo equity price-data update and persistence workflows. |
| `services/indicator/indicator_engine.py` | Technical indicator calculations and refresh orchestration. |
| `services/indicator/rs_engine.py` | Relative-strength calculation and persistence. |
| `services/nse/nse_data_service.py` | NSE index constituent and price-history ingestion. |
| `services/nse/nse_future_service.py` | India equity futures instrument refresh. |
| `services/nse/nse_overview_service.py` | NSE index overview data access and preparation. |
| `services/nse/nse_vix_service.py` | India VIX data updates and feature calculations. |
| `services/scanners/chandelier_buy/chandelier_buy_data_engine.py` | Chandelier Buy scanner input-data preparation. |
| `services/scanners/chandelier_buy/chandelier_buy_entry_engine.py` | Chandelier Buy scanner entry and signal assembly. |
| `services/scanners/chandelier_buy/chandelier_buy_logic_engine.py` | Chandelier Buy signal conditions. |
| `services/scanners/common/scanner_data_columns.py` | Shared scanner input and output column definitions. |
| `services/scanners/common/scanner_display_engine.py` | Shared scanner result formatting and display preparation. |
| `services/scanners/common/scanner_runner.py` | Common scanner execution orchestration. |
| `services/scanners/common/scanner_signal_store.py` | Shared persistence for scanner signals. |
| `services/scanners/future_short/future_short_data_engine.py` | Future Short scanner input-data preparation. |
| `services/scanners/future_short/future_short_entry_engine.py` | Future Short scanner entry and signal assembly. |
| `services/scanners/future_short/future_short_logic_engine.py` | Future Short signal conditions. |
| `services/scanners/momentum_buy/__init__.py` | Momentum Buy scanner package marker. |
| `services/scanners/momentum_buy/momentum_buy_data_engine.py` | Momentum Buy scanner input-data preparation. |
| `services/scanners/momentum_buy/momentum_buy_entry_engine.py` | Momentum Buy scanner entry and signal assembly. |
| `services/scanners/momentum_buy/momentum_buy_logic_engine.py` | Momentum Buy signal conditions. |
| `services/scanners/weekly_long/__init__.py` | Weekly Long scanner package marker. |
| `services/scanners/weekly_long/weekly_long_data_engine.py` | Weekly Long scanner input-data preparation. |
| `services/scanners/weekly_long/weekly_long_entry_engine.py` | Weekly Long scanner entry and signal assembly. |
| `services/scanners/weekly_long/weekly_long_logic_engine.py` | Weekly Long signal conditions. |
| `services/signals/signals_data_service.py` | Retrieves stored scanner signal data. |
| `services/strategy/common/strategy_runner.py` | Shared strategy execution orchestration. |
| `services/strategy/scanner_strategyI/strategy_data_engine.py` | Scanner Strategy I input-data preparation. |
| `services/strategy/scanner_strategyI/strategy_entry_engine.py` | Scanner Strategy I entry and signal assembly. |
| `services/strategy/scanner_strategyI/strategy_logic_engine.py` | Scanner Strategy I signal conditions. |
| `services/symbol/symbol_query_service.py` | Symbol and symbol-information database queries. |
| `services/symbol/symbol_service.py` | Symbol list refresh and maintenance workflows. |
