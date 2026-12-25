# StockAgent design and implementation reference

Last updated: 2026-12-25

This is the consolidated backup reference for future StockAgent sessions. It
records the user's design direction, the current application state, the
implementation already present, and the known next steps. Keep the root
`IMPLEMENTATION_STATUS.md` synchronized with changes.

> **2026-12-25 Security, Persistence & Session Update (authoritative):**
> - **Virtual Portfolio persistence fix:** Removed destructive `DELETE FROM virtual_transactions`/`virtual_positions` from `_apply_one_time_migrations()` (`database.py`, now non-destructive guard `preserve_virtual_portfolio_guard_2026_12_25`); hardened `_get_connection_pool()` with `check_connection`, `max_idle=300`, `reconnect_timeout=30`; removed all ephemeral `st.session_state.virtual_transactions` fallbacks in `ui/virtual_portfolio.py` so paper trading fails closed when PostgreSQL is unavailable.
> - **Persistent sessions & profile menu:** Added additive `user_sessions`, `auth_attempts`, and `users.role` (`schema.sql`); added `ui/session.py` (`sa_session` cookie, SHA-256-hashed server tokens, 24h atomic rotation, transient DB resilience, zero `localStorage`/URL-param tokens); converted top-right user badge in `ui/layout.py` into an **`st.popover`** dropdown with **My Profile**, **Settings**, and **Logout** confirmation dialog (`Yes, log out` / `Log out from all devices`).
> - **Security hardening:** Server-side brute-force rate limiting (`is_auth_rate_limited`, `is_registration_rate_limited`, `record_auth_attempt`), `clear_on_submit=True`, timing-safe dummy bcrypt verification, removed hardcoded `full_name="Nitesh Singh"` fallback, 10 MB / zip-bomb upload guard (`portfolio_data.py`), strict MFAPI numeric code + symbol/period allowlists (`ui/data.py`, `portfolio_refresh.py`), `.streamlit/config.toml` explicit XSRF/CORS/upload limits, and upgraded `curl-cffi>=0.15.0` (`0.17.1`) and `certifi>=2026.10.19` (`2026.11.20`).
> - **Platform/residual notes:** Streamlit Community Cloud cannot set `HttpOnly` or custom `CSP`/`HSTS` headers from Python app code (`sa_session` sets `SameSite=Lax; Path=/` + `Secure` on HTTPS); `pillow 13.0.0` (`GHSA-rr9w-vmjp-9cg9`, transitive, unused) has no upstream fix; GitHub Actions `STOCKAGENT_USERNAME` secret still needs updating to the 3–32 char `[a-z0-9._-]` login username.
> - **QA:** 66/66 unit tests, `py_compile`, `config.toml`, workflow YAML, `git diff --check`, OSV.dev scan, and live browser QA (`1440×900`, `980×844`, `390×844`, reload persistence + logout confirmation).

> **2026-12-21 Redesign Update:** Removed the redundant
> horizontal floating dock in `ui/layout.py`; added subtle CSS/SVG ambient
> financial motion graphics (`prefers-reduced-motion` safe), intrinsic
> `auto-fit` CSS grids fixing right-edge quote clipping, and mobile **Desktop
> site** mode (`<=1100px` / `980px`) + touch ergonomics. Split
> `ui/market_intelligence.py` into two independent top-level navy-gradient tab
> cards (**Stocks** vs **Mutual Funds**): Stocks features Top 10 cards (SVG
> monogram avatars, live INR market cap via `stock_market_caps()`, KPIs,
> `@st.dialog` 6-month candlestick chart), 12 clickable Sector cards × 10
> live-verified NSE tickers (`SECTOR_BASKETS`, 120 slots / 115 unique tickers;
> `SECTOR_TOP_5_BASKETS` kept as Top 5 slice) with real `Explore & Analyze Top
> 10 →` buttons opening an inline Sector Hero detail view (12-factor ranking
> cached per sector, quick jump dropdown, `Refresh prices`, and Top 5 preview
> expanders), bounded screener, and live NSE sector trends; Mutual Funds covers
> 26/26 live-verified Direct Growth schemes (18 Equity + 4 Debt + 4 Hybrid)
> with broad category filtering, risk badges, honest `"Check AMC / Groww"`
> expense ratio label, NAV chart dialogs, and MFAPI search. Added user-scoped
> `clear_virtual_portfolio(user_id)` (`database.py`), plus a clean empty state
> card, confirmation popover, and uncached **`Refresh prices`** button
> (`latest_prices_by_exchange` for NSE/BSE `.NS`/`.BO`, 2-min cache TTL,
> `Price source` column, UTC→IST timestamp) in `ui/virtual_portfolio.py`.
> (Note: the earlier destructive `clear_virtual_history_2026_12_21` startup
> migration was **removed on 2026-12-25** to prevent data loss.)

## 1. Product and architecture

StockAgent is a Streamlit/Python/PostgreSQL Indian-market portfolio and
investment-intelligence application.

| Area | Source |
|---|---|
| Streamlit entry point | `app.py` |
| Root configuration and route dispatch | `dashboard.py` |
| Login and account creation UI | `ui/auth.py` |
| Persistent session cookie & logout helpers | `ui/session.py` |
| Shared Streamlit shell and navigation | `ui/layout.py` |
| Cached market-data access | `ui/data.py` |
| Dashboard overview | `ui/dashboard_page.py` |
| Groww import and AI report UI | `ui/portfolio.py` |
| Stock/ETF and fund research | `ui/market_intelligence.py` |
| Paper-trading UI | `ui/virtual_portfolio.py` |
| Shared UI timezone | `ui/constants.py` |
| PostgreSQL persistence | `database.py` |
| PostgreSQL schema | `schema.sql` |
| Statement parsing and AI payload validation | `portfolio_data.py` |
| Shared market-data analysis | `market_data.py` |
| Portfolio refresh orchestration | `portfolio_refresh.py` |
| Scheduled refresh entry point | `morning_refresh.py` |
| Weekday/manual refresh workflow | `.github/workflows/portfolio-refresh.yml` |
| Browser smoke test | `tests/qa_browser_check.py` |
| Dashboard behavior check | `tests/qa_dashboard_check.py` |
| Database-helper regression test | `tests/qa_database_check.py` |
| Market-helper regression check | `tests/qa_market_check.py` |
| Portfolio/AI regression check | `tests/qa_portfolio_check.py` |
| Login visual source | `project_reference/assets/LoginPage.png` |
| Active login illustration | `static/login-illustration.svg`, backed up under `project_reference/assets/` |
| Legacy illustration assets | `static/login-hero.svg`, `static/login-terminal.svg` |

Existing integrations:

- Yahoo Finance for market prices and candles.
- MFAPI for mutual-fund list and NAV.
- User-uploaded Groww CSV/XLSX exports for real holdings; API sync is disabled.
- Gemini API for the existing AI explanation helper.
- PostgreSQL configured through `DATABASE_URL` or `POSTGRES_URL`.

Preserve these architectural constraints:

- Keep real Groww holdings separate from virtual positions and transactions.
- Virtual buy/sell must never call brokerage order APIs.
- Every user-owned database query must be scoped by authenticated `user_id`.
- Store timestamps in UTC (`TIMESTAMPTZ`); render IST only in UI.
- Keep secrets, API keys, Groww credentials, and TOTP seeds in environment
  variables or Streamlit secrets, never in the database or source control.
- Parameterize SQL values.
- Validate all financial inputs in Python/database helpers, not only widgets.
- Never silently replace database failure with a success-shaped persistence result.
- Recommended deployment: GitHub for source, Streamlit Community Cloud for the
  app runtime, and provider-neutral managed PostgreSQL (Neon is the suggested
  starting point). Store the database URL in host-managed secrets. Vercel is
  not the target for the native Streamlit server.

## 2. Current implementation state

### Present in source

- `dashboard.py` is the root route coordinator; `app.py` is the Streamlit
  entry point. User interface responsibilities are split into focused modules
  under `ui/`.
- `ui/auth.py` contains the active database-backed split-screen login and
  account-creation gate.
- `database.py` hashes account passwords with bcrypt and resolves authenticated
  UUID user IDs; unavailable PostgreSQL does not permit a local/shared-user
  bypass. Optional bootstrap accounts require explicit `APP_USERNAME` and
  `APP_PASSWORD` settings; no personal username is hard-coded.
- The login design is based on `assets/LoginPage.png`; the active transparent
  analyst/trend illustration is `assets/login-illustration.svg`.
- The sidebar currently uses `st.session_state.active_nav` for:
  Dashboard, My Portfolio, Virtual Portfolio, Market Intelligence, Watchlist,
  and Settings. Stock/ETF research and public mutual-fund analysis remain under
  Market Intelligence; saved holdings use internal asset tabs.
- Streamlit Cloud CPU mitigation removes the 60-second clock-only fragment and
  the global cache-clearing refresh button. Stock, ETF, and Market Intelligence
  scans are explicit, capped at 200 symbols, and retain results in session
  state so ordinary widget reruns do not repeat analysis.
- `ui/market_intelligence.py` owns stock/ETF scanning, candlestick charts, and
  MFAPI research; `ui/portfolio.py` owns Groww imports, holdings, and AI report
  display; `ui/virtual_portfolio.py` owns paper-trading screens.
- `ui/data.py` contains cached Streamlit adapters for shared market-data
  functions and external market/fund data.
- `portfolio_data.py` parses supported Groww stock and mutual-fund CSV/XLSX
  exports, computes local cost-basis P&L, and filters AI inputs and responses.
- `market_data.py` owns shared NSE security lookup, daily analysis, intraday
  indicators, quote retrieval, and benchmark metrics.
- `portfolio_refresh.py` refreshes each signed-in user's saved imports,
  snapshots and analysis reports; `morning_refresh.py` selects one account by
  configured username for the GitHub Actions runner.
- The scheduled refresh workflow validates that `DATABASE_URL` is an Actions
  secret and `STOCKAGENT_USERNAME` is an Actions variable before installing
  dependencies. `GEMINI_API_KEY` is optional; the workflow uses
  `actions/checkout@v5` and `actions/setup-python@v6` (Node.js 24).
- The My Portfolio route allows uploading one stock and one mutual-fund
  statement, shows separate saved holdings and local P&L, and exposes manual
  pre-market/intraday refresh buttons plus the latest AI report. Market
  Intelligence owns public fund-performance and stock/ETF research views.
- `schema.sql` now includes `portfolio_imports`, `portfolio_ai_reports`, and
  1M/2M/3M/6M/1Y target fields.
- Stock and ETF search now filters the NSE symbol universe before applying the
  scanner limit; Market Intelligence uses its search query before analysis.
  Technical analysis computes the Bollinger-band squeeze from scalar values.
- `schema.sql` contains users, watchlists, snapshots, analysis history,
  price history, user actions, refresh runs, virtual transactions, and virtual
  positions.
- `database.py` contains bcrypt helpers, user lookup/creation, scoped watchlist
  and snapshot helpers, virtual buy/sell, transaction history, and virtual
  positions. User IDs, symbols, amounts, and dates are validated in the helper
  layer; linked snapshot/analysis IDs are checked against the active user.
- A process-shared psycopg pool is created lazily with 1–5 connections and a
  10-second checkout timeout. Multi-write helper scopes use explicit
  transactions.
- Watchlist writes and `WATCH` action logging share one transaction. Virtual
  BUY/SELL history, active-position updates, and action logging also share one
  transaction. Identical portfolio snapshots are deduplicated.
- Uploaded Groww exports persist under `(user_id, asset_type)`. Re-importing
  the same file hash does not rewrite it; importing stocks does not replace a
  saved mutual-fund statement or vice versa.
- Manual and scheduled refreshes save quote/NAV updates, point-in-time
  snapshots, report history, analysis-history rows, and refresh-run status.
  Failures are surfaced without treating an unsuccessful write as success.
- The virtual portfolio UI has buy, sell, holdings, and history tabs, summary
  metrics, charges, and a realized-P&L history chart.
- The dashboard uses a light sky-blue theme, a five-minute cached Yahoo Finance
  index quote strip, and the authenticated user's saved Groww portfolio totals.
  Delayed or missing market data is labeled; market-open status is not inferred.
- My Portfolio displays All holdings, Stocks, ETFs, and Mutual funds tabs.
  ETF display classification is a name/symbol heuristic only; saved asset
  types and database rows are not changed.
- Global search routes to Market Intelligence and prefills the search input.
  Analysis still starts only after the user presses the scan button. The
  sidebar portfolio-analysis button navigates to saved reports instead of
  showing a placeholder AI response.
- QA scripts are grouped under `tests/`; root `app.py` and `dashboard.py`
  remain the launch path and route coordinator. Backend Python modules remain
  at the root for app and scheduled-workflow imports.
- Groww API/TOTP sync helpers and their dependencies have been removed from the
  current app. Only uploaded statements are supported until any future live
  sync is tied to an approved user identity.
- The supplied login SVGs are preserved in `project_reference/assets/`.

### Active login state

- The auth gate is implemented in `dashboard.py`; `app.py` executes that file.
- It has the split-screen light sky-blue design, Sign In / Create Account tabs,
  username and password fields, registration validation, and bcrypt-backed
  PostgreSQL authentication.
- A database-authenticated UUID is required before rendering user-owned data.
  If the database cannot initialize, the page displays an error and disables
  both submit actions; it does not fall back to a shared password or `"local"`
  user identity.
- The form uses native Streamlit widgets, including its password visibility
  control. No social sign-in or remember-me checkbox is present.
- The previous centered, single-password page in `app.py` is inactive history;
  do not restore it.

### Sky-blue dashboard design and QA organization

- `.streamlit/config.toml` sets a light theme (`#F8FBFF` background,
  `#0284C7` primary, `#0F172A` text, `#DBEAFE` borders) and a pale-blue sidebar.
- The login keeps the existing authentication flow while changing the dark
  story panel to pale blue and keeping the sign-in form on a white panel.
- The authenticated global header displays the current IST time and three
  Yahoo Finance index quotes with their quote date. Daily quote data may be
  delayed and is cached for five minutes.
- Dashboard summary metrics use only the signed-in user's saved Groww
  statements; virtual paper-trading totals are displayed separately. No
  example portfolio amounts are displayed.
- The test scripts are in `tests/`; focused UI renderers are under `ui/`. Shared
  backend modules remain at the repository root for app and workflow imports.
- QA on 2026-12-13:
  `python -m unittest tests.qa_market_check tests.qa_dashboard_check tests.qa_database_check tests.qa_portfolio_check`
  passed all 30 checks. Live PostgreSQL and browser screenshot verification
  were not performed during this redesign.

### 2026-12-21 bug fixes, interactive floating UI, and live link

- Live URL `https://stockagent-commandcentre.streamlit.app/` added to
  `README.md` and GitHub repository metadata (`homepageUrl`).
- Fixed Market Intelligence mutual-fund crash against the real MFAPI catalogue
  (`schemeCode`, `schemeName`, 38,157 schemes) with search, 50-row results,
  latest NAV, computed 1M/3M/6M/1Y returns, and `width="stretch"` charts.
- Fixed login contrast (`#0F172A` headline, `#FFFFFF` logo bars), muted
  disabled submit buttons (`#CBD5E1`/`#475569`), password length hint, and
  bottom illustration clearance at `1280×712`.
- Added floating UI system across `ui/layout.py`, `ui/auth.py`, and
  `ui/dashboard_page.py`: frosted-glass top command bar, ambient radial hero
  with pulsing cyan IST status dot, elevated quote cards with colored top
  accent strips, sticky Material-icon floating quick-action dock (stacked
  icon+label on `<=700px` mobile), equal-height KPI metric cards
  (`min-height: 164px`), Dashboard quick-action buttons, hover lift transitions,
  and `prefers-reduced-motion` support.
- Added `database.update_user_profile()`, wired Settings persistence, added
  Watchlist add/update/remove controls + batched quotes + IST timestamps, cached
  startup `init_database()` per URL digest for the real DB module, added
  `FOR UPDATE` row locks on `virtual_positions`, batched virtual portfolio
  quotes with trade reruns and IST history formatting, optimized single-pass
  Groww parsing (preserving valid symbols when NSE master is empty and
  handling dash/NA placeholders), fixed flat-price RSI (`50.0`), updated
  `.env.example`, made `tests/qa_browser_check.py` cross-platform, and removed
  stray duplicate `_.gitignore`.
- Fixed P&L valuation corruption root causes (2026-12-21): removed single-word
  `possible_symbols` matching in `portfolio_data.py` and `portfolio_refresh.py`
  (which mis-mapped names like `"Reliance Power Ltd"` → `"RELIANCE"` and
  `"Indian Oil Corporation Ltd"` → `"OIL"`), made ISIN authoritative and
  self-healing on refresh, tightened MFAPI plan/option matching
  (`DIRECT`/`REGULAR`, `GROWTH`/`IDCW`/`BONUS`), skipped total/summary rows in
  mutual-fund imports, and allowed re-uploading the same Groww statement to
  reset values whenever `refreshed_at IS NOT NULL`.
- Added Top 10 AI-ranked stocks (12-factor scoring, factor-scaled upside %,
  target, ATR stop-loss, hold days, confidence %, rationale, optional Gemini
  public-indicator notes), Top 10 Direct Growth mutual funds (18/18 live MFAPI
  match), live NSE sector index trends (`sector_index_performance()`), and
  Virtual Portfolio auto-analyze & buy at live NSE/BSE price (paper-only).
- Updated `.github/workflows/portfolio-refresh.yml` (2026-12-21) to accept
  `STOCKAGENT_USERNAME` from either `vars.STOCKAGENT_USERNAME` or
  `secrets.STOCKAGENT_USERNAME` after GitHub API inspection showed
  `STOCKAGENT_USERNAME` saved in Secrets and `DATABASE_URL` still absent from
  repository Actions secrets. After `DATABASE_URL` was added, run `50857654082`
  passed preflight and exited with `ValueError`; `morning_refresh.py` now emits
  safe step markers and allowlisted configuration error messages.
- QA on 2026-12-21:
  `.venv/bin/python -m unittest tests.qa_market_check tests.qa_dashboard_check tests.qa_database_check tests.qa_portfolio_check`
  passed all 47 tests; `py_compile`, `.streamlit/config.toml` TOML parse, and
  `git diff --check` passed; login (`8503`) and synthetic authenticated shell
  (`8504`) were visually inspected in Chromium.

### Environment and QA findings

- `py -3 -m py_compile app.py dashboard.py database.py qa_browser_check.py`
  passed.
- `py -3 qa_browser_check.py` passed: copy, full-height equal desktop columns,
  illustration load, equal-width segmented tabs, all create-account fields,
  no mobile horizontal overflow, no page errors, and no browser console errors.
- Streamlit `AppTest` had no uncaught app exception and rendered the expected
  PostgreSQL-unavailable alert.
- Streamlit agent API health was `ok`, its protocol reported `available`, and
  `POST /_stcore/agent/interact` returned `ready` with zero app exceptions and
  both authentication forms present.
- The running app rendered at `http://127.0.0.1:8503` and returned `ok` from
  the Streamlit health endpoint.
- Neither `ty` nor `mypy` is installed, so type checking was skipped without
  installing extra tooling.
- Live PostgreSQL authentication remains unverified. The local psycopg import
  fails before connecting: no `psycopg_c`, Windows Application Control blocks
  the binary DLL, and no `libpq` is installed.
- Groww credentials were not confirmed during the previous QA run.
- Browser QA covered the authentication page only; other route coverage
  remains outstanding.
- No cloud deployment, cloud database, or live user-isolation test has been
  performed.
- PostgreSQL RLS is not enabled; isolation is implemented in parameterized
  helper queries and ownership checks.
- The AI report currently uses an instrument's held/candidate status and
  whitelisted market indicators. It excludes quantities, basis, portfolio
  totals, P&L, and account identifiers. The report supports 1M/2M/3M/6M/1Y
  targets, but does not yet use the user's risk profile, watchlist intent, or
  past decisions and does not evaluate target outcomes against `price_history`.
  This is intentionally not described as learned behavioral personalization.
- The latest local checks passed: `py -3 qa_portfolio_check.py` (9 tests),
  `py -3 qa_market_check.py` (4 tests), and `py -3 qa_database_check.py`
  (11 mocked database tests). AppTest rendered the fail-closed login without
  uncaught exceptions; no live PostgreSQL, Gemini API, or hosted workflow was
  used. The local psycopg import is still blocked by Windows Application
  Control/libpq. The full requirements dry run passed on local Python 3.12 and
  the refresh workflow's dependencies resolved to Python 3.14 Linux wheels.
- Both previously supplied XLSX files parsed locally as their expected
  statement types and produced finite totals. No values were emitted and no
  database write or external API call was made.
- The implementation was published in `45487cb`; the remote Dev Container
  commit `39092db` was preserved in merge commit `dd40e67`. `origin/main` was
  verified at `dd40e67`. Cloud deployment and the scheduled workflow remain
  unverified pending their respective hosted checks and private configuration.
- Final handoff verification repeated Python compilation successfully. Browser
  QA initially could not connect because its temporary server was absent; after
  starting the server and confirming HTTP 200, all login checks passed and the
  temporary server was stopped.
- Local QA on 2026-12-13: `py -3 -m py_compile app.py dashboard.py database.py
  qa_browser_check.py qa_market_check.py` passed; `py -3 qa_market_check.py`
  passed all 3 tests.
- Public NSE data returned 2,648 symbols. RELIANCE search succeeded despite
  being outside the first 200 symbols; Yahoo Finance analysis returned RELIANCE
  and TCS rows for 2026-12-11.
- Local Streamlit at `http://127.0.0.1:8503` returned HTTP 200. AppTest had
  zero uncaught exceptions and showed the expected database-not-configured
  alert. The app was launched with dotenv disabled and database/Groww
  environment variables blank. Personal holdings were not accessed.

## 2.1 GitHub publication handoff

- Public repository: `https://github.com/niteshctz25/StockAgent`.
- The local project is on `main`, tracking `origin/main`.
- Initial source commit: `54b2cf6` (`Prepare StockAgent public release`).
- Remote `main` was verified against local `HEAD` after the push.
- `.gitignore` was verified to exclude `.env`, `.streamlit/secrets.toml`,
  `.venv.blocked`, and generated `qa_*.png` screenshots. Only the safe
  `.env.example` template is included; the real `.env` was not read.
- The repository was created as public and pushed through the signed-in GitHub
  UI and configured Git credential helper. No password or token was requested
  in chat.
- Next: deploy on Streamlit Community Cloud and place `DATABASE_URL` only in
  its Secrets settings. Verify database initialization, registration, sign-in,
  and user isolation before calling the service live.

## 2.2 Hosting attempt and database handoff

- The user approved a public Streamlit Community Cloud deployment from
  `niteshctz25/StockAgent` and asked for help selecting/configuring PostgreSQL.
- The user then paused public hosting and requested local stock-search QA.
- No Streamlit deployment or managed database was created. Chrome reported
  active input when opening a new tab; after re-observing and retrying, the
  action was interrupted again. Stop browser actions until Chrome is available.
- The project `.streamlit` folder contains only `config.toml`. The real `.env`
  was not read; no database URL or credential was requested or transferred.
- The local sign-in error is expected: the local QA process disabled dotenv
  and set database/Groww environment variables blank. The installed Windows
  PostgreSQL driver also fails to import because no `psycopg_c` or `libpq` is
  available and Application Control blocks the binary DLL.
- First next step: when Chrome is available, open Streamlit Community Cloud,
  authorize GitHub directly if prompted, then create an app from repository
  `niteshctz25/StockAgent`, branch `main`, entry point `app.py`.
- Neon is the suggested managed PostgreSQL provider. The user must complete
  provider account creation/authentication and enter the returned
  `DATABASE_URL` directly in Streamlit Cloud Secrets. Never ask the user to
  paste that secret into chat or handle it on their behalf.
- Until `DATABASE_URL` is configured, login and account creation remain
  disabled by design. After setup, verify app startup, schema initialization,
  registration, sign-in, and user isolation.
- The 2026-12-13 local stock-search fixes and `qa_market_check.py` are included
  in the update to `main`.
- The sky-blue dashboard work, `ui/` module extraction, and grouped `tests/`
  were pushed to `main` in commit `0ede656`; all 30 focused regression tests
  passed before publication.
- The 2026-12-15 and later scheduled refresh runs failed because the Actions
  environment had empty `DATABASE_URL` and `STOCKAGENT_USERNAME` values. The
  workflow now fails early with a configuration-specific message, and the
  README documents the required repository Actions secret/variable setup.
  Gemini remains optional for price/NAV refresh. Verify by setting the required
  values in GitHub Settings and manually dispatching a refresh.

## 2.3 PostgreSQL persistence and request flow

1. **Configuration and startup:** `dashboard.py` resolves `DATABASE_URL` or
   `POSTGRES_URL` from Streamlit Secrets or environment variables. Database
   helpers use a lazily opened, process-shared psycopg pool. `database.py`
   executes `schema.sql` during initialization. Optional
   bootstrap credentials are used only when both `APP_USERNAME` and
   `APP_PASSWORD` are explicitly set. No credential value is written to the
   database except bcrypt application-password hashes.
2. **Authentication and tenant scope:** registration validates inputs and
   stores a bcrypt hash; sign-in verifies that hash and establishes the UUID
   `user_id` in Streamlit session state. The dashboard requires that identity
   before rendering user-owned data. Data helpers validate the UUID and bind it
   as a SQL parameter in user-scoped reads/writes. Linked snapshots and analyses
   are checked to belong to the same user. The refresh-run update matches both
   run ID and user ID.
3. **Real portfolio imports:** the signed-in user uploads a Groww stock and/or
   mutual-fund CSV/XLSX statement. `portfolio_data.py` identifies its header
   after title rows, normalizes instrument/quantity/cost/value columns, and
   maps stock ISINs to NSE symbols when reference data is available. The
   database stores one import per `(user_id, asset_type)` plus a SHA-256 file
   fingerprint. Portfolio amounts and P&L are computed locally; this remains
   separate from the virtual portfolio. Live Groww API sync is disabled.
4. **Watchlist:** add/update uses `(user_id, symbol)` upsert semantics. The
   upsert and associated `WATCH` row in `user_actions` commit together. The
   database uniqueness constraint is per user and symbol.
5. **Virtual trading:** BUY inserts an immutable virtual transaction and
   creates/updates that user’s aggregate position; SELL checks that user’s
   available quantity, records allocated cost/realized P&L, and reduces or
   removes the position. Both flows write a corresponding `user_actions` row
   in the same transaction. These functions do not call Groww or brokerage
   order APIs.
6. **Portfolio refresh:** an explicit My Portfolio action or the
   `portfolio-refresh.yml` workflow invokes `refresh_user_portfolio` for one
   authenticated/account-selected `user_id`. It refreshes NSE quotes and
   matching MFAPI NAVs, persists imports/snapshots and `refresh_runs`, and
   builds an analysis report. Scheduled UTC times map to weekday 08:30 and
   09:30 IST; GitHub may delay scheduled execution.
7. **AI analysis and privacy:** `ai_market_instrument` whitelists instrument
   names/symbols and public market indicators. The Gemini request excludes
   quantity, average cost, invested/current portfolio value, P&L, and account
   identifiers. The report gives 1M/2M/3M/6M/1Y estimates and up to 10
   non-held NSE research candidates; MF intraday signals are not generated.
   The held/candidate flag is included. This does not yet learn from the
   user's risk profile, watchlist intent, or past decisions, and targets are
   not compared against `price_history`.

The local regression suite stubs the PostgreSQL driver and pool and mocks
database connections. It verifies pool configuration, helper input checks,
transaction grouping/rollback, action persistence, and linked-record
ownership, but it does not prove a live PostgreSQL connection or two-account
isolation. The user reported configuring the hosted `DATABASE_URL`; it was not
inspected or tested.

### Current hosted deployment check

- The user reports the app showed “in the oven” for about 14 hours and provided
  `https://stockagent-commandcentre.streamlit.app/`.
- The public page rendered “Your app is waking up!” rather than StockAgent. An
  anonymous `curl.exe -sS -I --max-redirs 0` request returned HTTP 303 to
  Streamlit’s app-auth path.
- User-provided Cloud logs confirm Python 3.14.11. The first dependency resolver
  failed building `pyarrow==16.1.0` with `ModuleNotFoundError: pkg_resources`;
  pip then fell back to a source archive for `pandas==2.2.3`.
- `requirements.txt` now pins `pandas==2.3.3`, `pyarrow==23.0.1`, and
  `curl-cffi==0.14.0`. PyPI provides CPython 3.14 Linux wheels for these
  compiled dependencies; Streamlit 1.68.0 accepts the pandas/PyArrow versions.
- A local `pip install --dry-run` resolved the full requirements under Python
  3.12. A cross-target Python 3.14 Linux wheel dry-run passed for pandas, NumPy,
  PyArrow, and curl-cffi. A completed Cloud rebuild is still pending.
- Next: watch Cloud logs for a successful rebuild and app startup, then verify
  the database and authentication flow. Share only fresh, redacted errors if
  the dependency build still fails.

### Public sign-up and Groww credentials

The current app no longer reads or accepts `GROWW_*` credentials and no longer
has a Groww API/TOTP sync path. Each user imports their own statement into a
row scoped by authenticated `user_id`. Do not reintroduce a shared Groww
credential unless access is restricted to the approved account. `DATABASE_URL`
remains server-side and user-owned data helpers scope operations by user ID.

The implementation was pushed to `origin/main` in commit `a8e989d`; the remote
branch was verified against that commit. The final status and documentation
sync is published as a follow-up commit.

## 3. Target authentication page

### Overall layout

- Modern fintech SaaS split-screen sign-in/create-account view.
- Desktop target: 16:9 widescreen.
- Left half: deep navy brand/feature panel.
- Right half: white authentication panel.
- Do not include Google, social login, or a checkbox.
- Use a two-way segmented tab: `Sign In` and `Create Account`.
- Use native Streamlit widgets for password, username, and forms.
- Use `static/login-illustration.svg` for the left-panel artwork; keep the
  supplied `LoginPage.png` as the screenshot reference.
- Preserve responsive behavior: stack panels on narrow screens and keep forms
  usable on mobile.

### Left brand panel

- Gradient: `#06142E` to `#11366B`.
- StockAgent brand at top with glowing electric-blue bar-chart icon badge.
- Headline: “Command Centre for Smarter Investing”.
- Subtitle: “AI-powered portfolio intelligence, live market insights and
  disciplined risk assessment built for modern investors.”
- Feature items:
  - AI-powered analysis
  - Real-time market signals
  - Disciplined risk assessment
- Feature markers/accent: cyan.
- Bottom visual: transparent glowing cyan analyst, candlesticks, and rising
  trend line from `login-illustration.svg`.
- High-contrast white text and muted blue-grey secondary text.

### Right sign-in panel

- Background: pure white `#FFFFFF`.
- Matching blue bar-chart icon and StockAgent logo near the top.
- Heading: “Welcome back”.
- Supporting copy: “Sign in to access your Command Centre”.
- Segmented switcher: “Sign In” / “Create Account”.
- Sign-in fields:
  - Username
  - Password, with visibility toggle where supported
- Input focus: soft blue border/focus ring.
- Primary action: full-width bright electric blue `#0EA5E9`.
- Button copy: “Unlock Dashboard →”.
- Footer: “STOCKAGENT COMMAND CENTRE • ISOLATED MULTI-USER TELEMETRY”.
- No social sign-in, no remember-me checkbox.

### Sign-up behavior

- Usernames must be normalized consistently and duplicates rejected.
- Require username, full name, password, and password confirmation.
- Validate non-empty inputs and reasonable password length on the server.
- Hash password using bcrypt or an equivalent standard password hash.
- Do not persist the raw password or expose credential values in logs/errors.
- Signup must fail explicitly if PostgreSQL is unavailable.
- Sign-in must resolve the database user UUID and use that UUID for every
  subsequent user-owned query.

## 4. Target authenticated dashboard

### Main frame

- White sidebar `#FFFFFF`.
- Sidebar brand: StockAgent blue bar-chart icon and subtitle “Your Market. Your
  Intelligence.”
- Main canvas: soft cool grey `#F4F7FC`.
- Top bar contains:
  - rounded search field: “Search any stock, company or topic...”
  - notification bell
  - blue `NS` avatar
  - user name (existing example: Nitesh Singh)
- Hero is a soft blue gradient, `#E8F1FD` to `#BDD7FB`.
- Hero text:
  - StockAgent
  - “Your Market. Your Intelligence. Your Edge.”
  - dark navy pill with a green live dot and IST timestamp.
- Hero right side uses market candlestick/rising-arrow motif. Existing SVG may be
  used as visual reference, not as false live data.

### Navigation

The latest target prompt names:

- Dashboard
- Stocks
- ETFs
- Mutual Funds
- Market Intelligence
- Portfolio / My Portfolio
- Watchlist
- Settings

Prior explicit requirement keeps Virtual Portfolio as a distinct route. Preserve
that route alongside these unless the product owner explicitly removes it.
Avoid duplicating the same route controls in both sidebar and main content unless
the route design is deliberately updated.

The previous sidebar has Dashboard, My Portfolio, Virtual Portfolio, Stocks,
ETFs, Mutual Funds, Market Intelligence, Watchlist, Settings. Maintain that
working route list while applying the visual refresh.
- Current sidebar refresh guidance points users to My Portfolio. There is no
  timer-based refresh toggle or global cache-clearing refresh button.

### Screener behavior

- Stocks and ETFs offer explicit scan sizes of 50, 100, or 200 (default 100).
- Market Intelligence offers scan sizes of 50, 100, or 200 (default 50), plus
  a separate maximum display-row control.
- Scan results persist in the current Streamlit session; scans do not rerun
  when unrelated widgets trigger a page rerun.
- The UI labels these as partial scans (up to the selected count), not as a
  full-universe ranking.

### Dashboard content

- Main portfolio card title: “Groww portfolio”.
- Portfolio refresh controls are on My Portfolio; the sidebar directs users
  there and has no periodic auto-refresh control.
- Three portfolio summary metrics:
  - Current Value
  - Total Invested
  - Overall P&L with percentage.
- Portfolio freshness indicator: show statement-save and market-refresh times;
  never claim a live Groww sync.
- AI insights section:
  - 1-, 2-, 3-, and 6-month plus 1-year target estimates
  - held vs. new research-candidate status
  - recommendation and confidence, with rationale.
- Only show real values from available sources. Never display example figures as
  if they were live account holdings. Mark delayed/unavailable data clearly.
- AI output is informational, not guaranteed predictions.

### My Portfolio and Mutual Funds import UI

- Both routes use the same per-user Groww statement importer; users may select
  one stock file and one mutual-fund file together.
- The import action is explicit and replaces only the selected asset type.
- Show separate stock/fund tables and local invested/current/P&L values.
- Show the source statement date, last save, and quote-refresh time; timestamps
  are rendered in IST.
- Provide manual pre-market and intraday refresh choices. Do not call Gemini
  automatically on page load or upload.
- The report shows its run type/time, targets through 1Y, held/candidate status,
  and rationale. Keep delayed quote, uncertainty, and no-order disclaimers
  visible.

## 5. Design system: visual values

### Target palette

| Role | Value |
|---|---|
| Auth panel | `#06142E` to `#11366B` gradient |
| Auth panel text | `#FFFFFF` |
| Auth secondary copy | muted blue-grey |
| Electric blue button | `#0EA5E9` |
| Existing navigation blue | `#0B63E5` |
| Dashboard background | `#F4F7FC` |
| Primary surface | `#FFFFFF` |
| Hero start | `#E8F1FD` |
| Hero end | `#BDD7FB` |
| Existing navy text | `#0F172A` / `#102A43` |
| Existing muted text | `#64748B` |
| Positive | `#16A34A` / `#15803D` |
| Negative | `#D9485F` / `#B91C1C` |
| Border | `#DDE7EF` / `#E2E8F0` |
| Cyan illustration accent | `#00BFAE`, `#48AAFF`, `#55C8FF` |

### Existing dashboard dimensions to preserve where appropriate

- Main content max width: 1450 px.
- Desktop page padding: 2.5 rem left/right, 4.2 rem top, 2 rem bottom.
- Mobile page padding: 12 px top, 10 px horizontal, 80 px bottom.
- Desktop sidebar brand title: 23 px.
- Search input: 24 px radius, 14 px text.
- Profile avatar: 36 px circle.
- Dashboard hero: 18 px radius, current padding 30 px 38 px.
- Metric cards: 14–16 px radius, white, fine border, subtle shadow.
- Main content cards: commonly 12–18 px radius.
- Mobile breakpoint used in current CSS: 700 px.
- On mobile, columns collapse to full width and sidebar uses 18 rem.

### Prior centered login style kept as historical reference

The earlier `app.py` login style had:

- pale `#F7FBFF` background with two soft blue radial glows;
- centered 520 px-wide page;
- 24 px white login card with `#DBEAFF` border and soft blue shadow;
- 74 px icon box with 22 px radius;
- 38 px navy `#102A43` title;
- 52 px inputs and button;
- 20 px form radius;
- blue gradient action.

This is not the latest target. The latest target is the split-screen design in
section 3. Keep the old implementation only as provenance; do not make it the
active design by accident.

## 6. PostgreSQL table responsibilities

The production schema should include the following tables and indexes:

- `users`: UUID, unique username, full name, password hash, risk profile,
  created timestamp, last login.
- `watchlists`: user-owned symbol, asset name/type, target buy price, notes,
  added timestamp, unique user/symbol.
- `price_history`: shared market reference price candles, unique symbol/exchange/
  date.
- `portfolio_snapshots`: user-owned point-in-time holdings JSON, invested value,
  current value, P&L, percentage, captured timestamp.
- `analysis_history`: user-owned symbol analysis, horizon targets, recommendation,
  confidence, rationale, optional source snapshot, analyzed timestamp.
- `user_actions`: user-owned Buy/Hold/Sell/Trim/Watch decisions and optional
  execution details.
- `refresh_runs`: market/portfolio refresh start, status, result/error and
  timestamps.
- `virtual_transactions`: immutable user-owned BUY/SELL history, price, quantity,
  brokerage, other charges, notes, realized P&L / allocated basis for sells.
- `virtual_positions`: cached active quantities and cost basis, fully separate
  from Groww holdings.

Required indexes include user/date, user/symbol, and symbol/exchange/date indexes.
All numeric prices and quantities should use `NUMERIC`, not floating-point SQL
types. All timestamps should use `TIMESTAMPTZ` UTC defaults.

## 7. Remaining implementation plan

1. Check Streamlit Cloud startup logs for successful schema initialization, then
    use two test accounts to verify registration/sign-in and isolation of
    watchlists, snapshots, actions, and virtual portfolios. The user reports
    adding `DATABASE_URL` to Streamlit Secrets; do not request or inspect it.
2. Resolve the local `psycopg` / `libpq` Application Control blocker or use the
    approved cloud Linux runtime for live PostgreSQL integration checks.
3. Consider RLS policies as defense in depth alongside the existing
    user-scoped helpers.
4. Test duplicate usernames, invalid credentials, password hashing, and virtual
    BUY, partial/full SELL, cost basis, charges, realized P&L, overselling, and
    persistent history against PostgreSQL.
5. Decide whether user-derived risk/watchlist/decision context may be used for
    behavioral personalization without sending disallowed financial details to
    Gemini; implement that context only after the data scope is approved.
6. Implement recommendation target outcome checks against `price_history`.
7. Replace static Dashboard market numbers with verified live data or explicitly
    show unavailable/delayed state.
8. Complete every route smoke test and preserve fresh screenshots of login and
    dashboard after design approval.

## 8. QA checklist

- [x] Latest UI extraction regression suite:
  `python -m unittest tests.qa_market_check tests.qa_dashboard_check tests.qa_database_check tests.qa_portfolio_check`
  — 30 tests passed.
- [x] Latest full-source syntax check:
  `python -m py_compile app.py dashboard.py database.py market_data.py portfolio_data.py portfolio_refresh.py morning_refresh.py ui\__init__.py ui\constants.py ui\auth.py ui\data.py ui\layout.py ui\dashboard_page.py ui\portfolio.py ui\market_intelligence.py ui\virtual_portfolio.py tests\qa_browser_check.py tests\qa_dashboard_check.py tests\qa_database_check.py tests\qa_market_check.py tests\qa_portfolio_check.py`
  — passed.
- [x] `.streamlit\config.toml` parsed successfully with Python `tomllib`;
  `git --no-pager diff --check` passed.
- [x] `.github/workflows/portfolio-refresh.yml` parsed successfully with
  PyYAML; its Bash preflight rejected missing required settings and accepted
  dummy configured values.
- [ ] Verify a scheduled refresh by configuring the required Actions
  secret/variable and manually dispatching a run.
- [ ] Browser screenshot QA and authenticated hosted/PostgreSQL checks remain
  unverified; see the latest `IMPLEMENTATION_STATUS.md` entry.
- [x] `py -3 -m py_compile app.py dashboard.py database.py market_data.py portfolio_data.py portfolio_refresh.py morning_refresh.py qa_market_check.py qa_database_check.py qa_portfolio_check.py`
- [x] `py -3 qa_market_check.py` — 4 market-helper tests passed.
- [x] `py -3 qa_portfolio_check.py` — 9 portfolio/AI tests passed.
- [x] `py -3 qa_database_check.py` — 11 mocked database-helper tests passed.
- [x] `py -3 -m pip install --dry-run --ignore-installed -r requirements.txt` —
  dependency resolution passed without installing packages.
- [x] AppTest unauthenticated smoke check — zero uncaught exceptions; expected
  fail-closed PostgreSQL alert shown.
- [ ] Start `streamlit run app.py` and verify no startup traceback.
- [x] Capture and verify split-screen sign-in at desktop and mobile widths.
- [ ] Create a user against PostgreSQL and confirm the database stores a bcrypt hash, not plaintext.
- [ ] Sign in with valid credentials and reject invalid credentials.
- [ ] Confirm two database users see distinct watchlists, snapshots, actions,
  recommendations, and virtual portfolios.
- [ ] Open each navigation route and confirm no browser/server exceptions.
- [ ] Verify actual Groww page has no path to virtual order functions.
- [ ] Run PostgreSQL schema/init and transaction tests.
- [ ] Update `IMPLEMENTATION_STATUS.md` and this reference backup with exact
  command outcomes.
