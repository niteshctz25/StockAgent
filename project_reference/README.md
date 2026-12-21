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

Latest handoff (2026-12-21): completed the investment dashboard redesign on top
of the existing Streamlit/Python/PostgreSQL stack (Framer Motion omitted per
stack constraint). Removed the redundant horizontal floating dock, fixed
right-edge quote clipping with intrinsic `auto-fit` CSS grids, added subtle
CSS/SVG ambient financial motion graphics (`prefers-reduced-motion` safe), and
added mobile **Desktop site** mode (`980px`) and touch ergonomics. Split Market
Intelligence into two completely independent tab cards: **Stocks** (Top 10 cards
with SVG monograms, live INR market caps, KPIs, and `@st.dialog` 6-month
candlestick modals; 12 clickable Sector cards × 10 verified NSE stocks each
(`115` unique tickers) with inline Top 10 12-factor analysis view, jump
dropdown, batched `quick_quote_table()`, and Top 5 preview expanders; bounded
screener; NSE sector trends) and **Mutual Funds** (26/26 live-verified Direct
Growth schemes across Equity/Debt/Hybrid, risk badges, `"Check AMC / Groww"`
expense ratio label, NAV dialogs, and MFAPI search). Added `app_migrations` +
one-time idempotent virtual-only history clear migration
(`clear_virtual_history_2026_12_21`), user-scoped `clear_virtual_portfolio()`,
and a clean empty state card + uncached **`Refresh prices`** button
(NSE/BSE `.NS`/`.BO`, 2-min cache TTL, `Price source` column, IST timestamp)
in `../ui/virtual_portfolio.py`. QA passed: 56 unit tests, 120/120 live NSE
sector tickers, 26/26 live MFAPI matches, `py_compile`, `config.toml` parse,
`git diff --check`, and browser visual QA (`1440×900`, `980×844` mobile Desktop
site, `390×844`, plus clickable Defence sector detail flow). Remaining hosted
action: update `STOCKAGENT_USERNAME` GitHub Actions secret to the 3–32 char
`[a-z0-9._-]` login username (run `50858223740` connected to PostgreSQL
cleanly and stopped on username format). See `DESIGN_AND_IMPLEMENTATION.md` and
`../IMPLEMENTATION_STATUS.md` for details.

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
