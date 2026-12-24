# Project guidance for AI agents

## What this project does

This is a Python and Streamlit market-intelligence dashboard backed by PostgreSQL.
The main UI is `app.py`. UI routing lives under `operations/`, reusable business
logic and data access live under `services/`, database code lives under
`database/`, and shared configuration lives under `config/`.

## Working in this repository

- Read the existing implementation and follow its module boundaries before
  changing code. Keep UI rendering in `operations/` and reusable data or
  calculations in `services/`.
- Preserve existing database and dataframe conventions. Check the relevant
  schema and query call sites before changing persisted data.
- Do not connect to, write to, or alter a live database or call paid/external
  data services without explicit user approval.
- Read `README.md` for conventions on queries, bulk writes, failures, caching and
  styling before adding code.
- Never copy credentials into prompts, logs, tests, or new files. Use the
  project's supported secret or environment configuration: `config/settings.py`
  reads environment variables and the git-ignored `.env` file.
- Treat market signals as analytical outputs, not investment recommendations.
  State assumptions and data limitations; do not imply profitability.
- Avoid look-ahead bias in market calculations. Align observations by symbol
  and date, and account for exchange calendars and time zones where relevant.
- Keep changes focused. Do not modify generated data, scanner output, logs, or
  unrelated styling.
- Validate with `ruff check .` and `pytest`. Database tests need `MI_DB_NAME` set
  to a database whose name contains `test`; never point them at real data.
- Run the smallest relevant validation available. If validation needs database
  access, credentials, or external services, explain that rather than silently
  skipping or substituting results.
