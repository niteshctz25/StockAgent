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

Latest handoff: the public source repository is
`https://github.com/niteshctz25/StockAgent`. Local Python compilation and
focused QA passed: nine mocked PostgreSQL-helper checks and three
market-helper checks. No live PostgreSQL connection or hosted user-isolation
test was performed; personal holdings and the reported Streamlit secret were
not accessed. See `DESIGN_AND_IMPLEMENTATION.md` for exact commands, the
architecture flow, and remaining hosted-database checks.

The PostgreSQL implementation was pushed in commit `a8e989d`; the final
handoff/reference synchronization is a follow-up commit on `main`.
The user-provided live URL currently displays “Your app is waking up!”; owner
Cloud logs identified Python 3.14.11 and a PyArrow 16.1 source-build failure.
`requirements.txt` now uses pandas 2.3.3, PyArrow 23.0.1, and curl-cffi 0.14.0;
Cloud rebuild verification is pending. With public sign-up enabled, do not
configure app-wide Groww credentials until live sync access is restricted to
the owner.

## Current root sources

- Entry point: `../app.py`
- Main Streamlit UI: `../dashboard.py`
- Database access: `../database.py`
- PostgreSQL schema: `../schema.sql`
- Browser QA script: `../qa_browser_check.py`
- Database-helper QA script: `../qa_database_check.py`
- Market-helper QA script: `../qa_market_check.py`
- Visual source assets: `../static/login-hero.svg`, `../static/login-terminal.svg`,
  and `../static/login-illustration.svg`
