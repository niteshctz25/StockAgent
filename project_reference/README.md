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

Latest handoff (2026-12-25): completed full security audit, Virtual Portfolio
data-loss fix (removed destructive `DELETE FROM virtual_*` startup migration,
hardened connection pool with `check_connection`, disabled ephemeral local
session-state fallback so Virtual Portfolio fails closed without PostgreSQL),
persistent login across browser refreshes (`user_sessions` + `auth_attempts` +
`users.role` in `../schema.sql`, new `../ui/session.py` opaque `sa_session`
cookie with SHA-256 server hashes, 24h rotation, transient DB resilience),
top-right account `st.popover` dropdown (**My Profile**, **Settings**, and
**Logout** confirmation dialog revoking server session(s)), server-side rate
limiting, timing-safe auth, 10 MB/zip-bomb upload caps, strict MFAPI/symbol
allowlists, `.streamlit/config.toml` explicit XSRF/CORS/upload settings, and
`curl-cffi>=0.15.0` (`0.17.1`) + `certifi>=2026.10.19` (`2026.11.20`) upgrades.
QA passed: 66/66 unit tests, `py_compile`, `config.toml`, workflow YAML,
`git diff --check`, OSV.dev scan, and live browser QA (`1440×900`, `980×844`,
`390×844`). Residual/platform notes: Streamlit Cloud cannot attach `HttpOnly`
or custom CSP/HSTS headers from Python app code; `pillow 13.0.0`
(`GHSA-rr9w-vmjp-9cg9`) is transitive/unused with no upstream fix;
`STOCKAGENT_USERNAME` GitHub Actions secret still needs updating to the 3–32
char `[a-z0-9._-]` login username. See `DESIGN_AND_IMPLEMENTATION.md` and
`../IMPLEMENTATION_STATUS.md` for details.

Prior handoff (2026-12-21): completed dashboard redesign (independent Stocks &
Mutual Funds tabs, 12×10 clickable Sector cards, 26/26 live-verified Direct
Growth MFs, Virtual Portfolio empty state + `Refresh prices` button).

## Current root sources

- Entry point: `../app.py`
- Route coordinator: `../dashboard.py`
- Streamlit UI package: `../ui/` (auth, session, layout, data, dashboard,
  portfolio, market intelligence, and virtual portfolio)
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
