# StockAgent project reference backup

This folder bundles the design and implementation reference for future work.
It is safe to copy this folder as a standalone backup; it contains no credentials.

## Contents

- `DESIGN_AND_IMPLEMENTATION.md` — current architecture, verified work, next
  steps, design specifications, login recovery, security rules, and QA history.
- `assets/LoginPage.png` — supplied split-screen authentication design source.
- `assets/login-hero.svg` — copy of the supplied dark market-analyst artwork.
- `assets/login-terminal.svg` — copy of the supplied terminal illustration.
- `assets/login-illustration.svg` — transparent cyan analyst and rising-market
  artwork used by the active login page.

The root `IMPLEMENTATION_STATUS.md` remains the active session handoff. Update
both it and this folder's consolidated guide whenever implementation, behavior,
architecture, security, QA, or known gaps change. Update the design sections
when the UI/design changes, and keep this index current when the backup contents
change.

Latest handoff: local Python compilation passed. Focused QA passed:
`python -m unittest tests.qa_market_check tests.qa_dashboard_check tests.qa_database_check tests.qa_portfolio_check`
(30 tests). The test scripts are grouped under `../tests/`; Streamlit entry
files and shared backend modules remain at the repository root. The local agent
API rendered the fail-closed login
without uncaught app exceptions. No live PostgreSQL
import, Gemini request, or scheduled workflow was run; the supplied workbooks
were parsed locally only. The local
psycopg driver is blocked by Windows Application Control/libpq. See
`DESIGN_AND_IMPLEMENTATION.md` for exact QA commands, privacy scope, known
limits, CPU-throttle mitigation, current sky-blue design, and next steps. The
UI has no 60-second timer, and market scans are explicit and capped at 200
symbols.

The latest CPU-throttle mitigation and synchronized QA handoff were pushed to
`main` in commit `fab8d29`. Previous commits contain the PostgreSQL and
portfolio-import implementation.
The dashboard module extraction and grouped QA scripts were pushed to `main` in
commit `0ede656` after 30 regression tests, Python compilation, TOML parsing,
and `git diff --check` passed.
Scheduled refresh runs on 2026-12-15 through 2026-12-18 failed because the
GitHub Actions `DATABASE_URL` secret and `STOCKAGENT_USERNAME` variable were
empty. The workflow now preflights these settings and uses Node.js 24 action
versions; configure the values privately and manually dispatch to verify.
The user-provided live URL previously displayed “Your app is waking up!”; owner
Cloud logs identified Python 3.14.11 and a PyArrow 16.1 source-build failure.
`requirements.txt` now uses pandas 2.3.3, PyArrow 23.0.1, and curl-cffi 0.14.0;
Portfolio import and analysis code is published on `main` at `dd40e67`; live
Groww API sync has been removed and the app accepts per-user statement uploads
only. Streamlit Cloud deployment and scheduled workflow execution are not yet
verified; the workflow needs private GitHub Actions secrets and the account
variable before it can run successfully.

## Current root sources

- Entry point: `../app.py`
- Route coordinator: `../dashboard.py`
- Streamlit UI package: `../ui/` (auth, layout, data, dashboard, portfolio,
  market intelligence, and virtual portfolio)
- Database access: `../database.py`
- PostgreSQL schema: `../schema.sql`
- Portfolio parsing and AI payload validation: `../portfolio_data.py`
- Shared market-data analysis: `../market_data.py`
- Portfolio refresh orchestration: `../portfolio_refresh.py`
- Scheduled refresh runner: `../morning_refresh.py`
- Scheduled/manual workflow: `../.github/workflows/portfolio-refresh.yml`
- Browser QA script: `../tests/qa_browser_check.py`
- Dashboard QA script: `../tests/qa_dashboard_check.py`
- Database-helper QA script: `../tests/qa_database_check.py`
- Market-helper QA script: `../tests/qa_market_check.py`
- Portfolio/AI QA script: `../tests/qa_portfolio_check.py`
- Visual source assets: `../static/login-hero.svg`, `../static/login-terminal.svg`,
  and `../static/login-illustration.svg`
