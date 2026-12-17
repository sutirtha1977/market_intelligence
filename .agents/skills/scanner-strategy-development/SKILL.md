---
name: scanner-strategy-development
description: Use when implementing or changing scanner signals, strategy calculations, scanner execution, or signal display in this project.
---

# Scanner and strategy development

Use this playbook for signal logic and strategy work in the market-intelligence
application.

## Follow the project structure

- Scanners are organized under `services/scanners/<scanner>/`; keep data
  preparation, logic, and entry/display responsibilities in their existing
  modules.
- Shared execution and signal persistence live under
  `services/scanners/common/`.
- Strategy modules live under `services/strategy/`.
- UI orchestration belongs in `operations/`; keep reusable calculations out of
  Streamlit view code.
- Trace callers and persisted signal columns before changing an interface.

## Make calculations auditable

- Express signal conditions as named, reviewable filters and preserve input
  dataframe immutability by working on a copy when modifying data.
- Verify required columns and handle empty, missing, zero, and insufficient
  history cases explicitly.
- Align rolling indicators and comparisons by symbol and date. Ensure every
  feature used for a signal would have been available at that point in time;
  avoid future data leakage.
- Preserve existing output columns and signal identity unless the requested
  change requires a migration or downstream update.
- Explain thresholds and assumptions in plain language; do not silently tune
  thresholds to make results appear better.

## Validate safely

- Add focused tests for boundary conditions and representative signal logic
  when the repository's test setup permits.
- Do not launch a scanner that writes to PostgreSQL or changes stored signals
  without explicit user approval.
- Report the validation performed and any limitations due to unavailable
  historical data or database access.
- Describe scanner results as research analytics, not investment advice or
  guaranteed performance.
