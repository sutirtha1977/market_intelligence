---
name: market-data-pipeline
description: Use when changing or troubleshooting this project's market-data fetching, validation, normalization, indicators, or PostgreSQL persistence.
---

# Market data pipeline

Use this playbook for changes that move market data from a provider or local
file into the project's services, calculations, database, or dashboard.

## Trace the existing path

1. Identify the asset type and existing provider/service entry point under
   `services/`.
2. Follow its callers into `operations/` and its database reads or writes into
   `database/`.
3. Check `config/db_config.py` for asset-to-table mappings and
   `database/connection.py` for the established connection pattern.
4. Reuse shared validation and utility code under `services/common/` instead of
   creating parallel conventions.

## Data correctness

- Preserve the project's existing symbol, asset type, timeframe, and column
  naming conventions.
- Validate required columns and types before calculating or persisting data.
- Check date ranges, duplicates, missing values, units, and symbol identity.
- Join price and indicator data using the appropriate symbol, timeframe, and
  date keys; do not assume row order is aligned.
- Handle exchange-local dates and market calendars deliberately. Do not treat
  weekends or holidays as ordinary trading sessions.
- Make provider failures and malformed data visible through the project's
  logging/error conventions. Do not return plausible-looking empty results to
  hide failures.
- Keep SQL parameterized and use the existing pooled connection helpers.

## Safety and verification

- Never put credentials in code, logs, prompts, or test fixtures.
- Do not make external provider calls or database writes without explicit user
  approval.
- Prefer focused tests for transformations and validation. Clearly state when
  integration checks could not run because they require a provider or database.
- Describe the data inputs, assumptions, and limitations; do not characterize
  derived market information as a guaranteed outcome.
