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
`https://github.com/niteshctz25/StockAgent`; `main` is pushed and verified.
Local StockAgent QA passed, including three market-helper regression checks.
The local server is running at `http://127.0.0.1:8503` without database or
Groww credentials; the PostgreSQL login error is expected, and personal
holdings were not accessed. See
`DESIGN_AND_IMPLEMENTATION.md` for exact commands and current blockers.

## Current root sources

- Entry point: `../app.py`
- Main Streamlit UI: `../dashboard.py`
- Database access: `../database.py`
- PostgreSQL schema: `../schema.sql`
- Browser QA script: `../qa_browser_check.py`
- Market-helper QA script: `../qa_market_check.py`
- Visual source assets: `../static/login-hero.svg`, `../static/login-terminal.svg`,
  and `../static/login-illustration.svg`
