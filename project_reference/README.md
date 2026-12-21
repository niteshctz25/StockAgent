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

Latest handoff (2026-12-21): live site URL
`https://stockagent-commandcentre.streamlit.app/` added to `../README.md` and
GitHub repository metadata. Fixed the Market Intelligence MFAPI crash (search +
NAV history + 1M/3M/6M/1Y returns), login headline contrast & disabled button
state, Settings profile persistence (`database.update_user_profile`), Watchlist
add/update/remove controls + batched quotes + IST timestamps, virtual portfolio
batched quotes/reruns/row locks, cached startup schema initialization,
single-pass Groww parsing, and cross-platform `tests/qa_browser_check.py`.
Added an interactive floating UI (glass top bar, ambient pulsing hero, floating
quote cards with accent strips, sticky Material-icon quick-action dock,
equal-height KPI cards, Dashboard quick actions, and reduced-motion support).
Removed stray duplicate `../_.gitignore`. Fixed portfolio P&L corruption by
removing single-word symbol guessing (e.g. `"Reliance Power Ltd"` → `RELIANCE`,
`"Indian Oil Corporation Ltd"` → `OIL`), making ISIN authoritative and
self-healing on refresh, tightening MFAPI plan/option matching, skipping
mutual-fund summary rows, and allowing re-upload recovery when
`refreshed_at IS NOT NULL`. Added Top 10 multi-factor/AI stocks (with target,
stop-loss, upside %, hold days, confidence %, rationale), Top 10 Direct Growth
mutual funds (18/18 live MFAPI match), live NSE sector trends, and Virtual
Portfolio auto-analyze & buy at live price (paper-only). Focused QA passed:
`.venv/bin/python -m unittest tests.qa_market_check tests.qa_dashboard_check tests.qa_database_check tests.qa_portfolio_check`
(47 tests), Python compilation, TOML parsing, `git diff --check`, and browser
inspection of login (`8503`) and synthetic authenticated shell (`8504`).
No live PostgreSQL import, Gemini request, or scheduled workflow was run in this
session; both `DATABASE_URL` and `STOCKAGENT_USERNAME` are now saved in GitHub
Actions Secrets, run `50857654082` passed preflight and stopped with
`ValueError`, and `morning_refresh.py` now prints safe step-level diagnostics. See
`DESIGN_AND_IMPLEMENTATION.md` and `../IMPLEMENTATION_STATUS.md` for full
details and remaining hosted verification steps.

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
