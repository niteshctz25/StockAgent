# StockAgent Implementation Status

Last updated: 2026-12-25

This file is the project handoff record. Update it after every implementation session:

1. Record each completed change, including the affected file and user-visible behavior.
2. Record QA commands and results.
3. Record unresolved issues and the first exact next step.
4. Do not overwrite older session entries. Add a new dated entry at the top.
The newest dated section is authoritative; older dated sections preserve the
project state at the time and may be superseded by later implementation.

## 2026-12-25 Security audit, Virtual Portfolio persistence fix, persistent sessions & profile dropdown

### Completed

- **Virtual Portfolio data-loss root cause fixed (`database.py`, `ui/virtual_portfolio.py`):**
  - Removed the destructive `DELETE FROM virtual_transactions` and `DELETE FROM virtual_positions` startup migration from `_apply_one_time_migrations(conn)` (replaced with non-destructive guard `preserve_virtual_portfolio_guard_2026_12_25`). Existing virtual portfolio rows are never deleted or reset on startup, deploys, or scheduled `morning_refresh.py` runs.
  - Hardened `_get_connection_pool()` with `check=ConnectionPool.check_connection`, `max_idle=300`, and `reconnect_timeout=30` to avoid stale idle connections on serverless PostgreSQL (Neon).
  - Removed all ephemeral in-memory `st.session_state.virtual_transactions` fallback paths (manual buy, auto-buy, sell, clear) and unused `_positions_from_local_transactions()`; Virtual Portfolio now **fails closed** when PostgreSQL is unavailable so paper trades can never appear saved in temporary memory and vanish later.
- **Auto-logout on refresh fixed with persistent server-side sessions (`schema.sql`, `database.py`, `ui/session.py`, `dashboard.py`, `ui/auth.py`):**
  - Added additive-only tables `user_sessions` (opaque SHA-256-hashed 256-bit random tokens, `expires_at`, `last_seen_at`, `revoked_at`, `user_agent_hash`) and `auth_attempts` (hashed rate-limit events), plus `users.role` (`USER`/`ADMIN`). Zero `DELETE`/`DROP`/`TRUNCATE` against user or portfolio tables.
  - Added `ui/session.py` reading `sa_session` from `st.context.cookies` (strict regex validation) and emitting a zero-height cookie write/clear script (`Path=/; SameSite=Lax; Max-Age=...` + `; Secure` on HTTPS). No tokens are stored in `localStorage`, `sessionStorage`, or URL query parameters.
  - Restores authenticated sessions across browser refreshes and new tabs, atomically rotates tokens older than 24h (`FOR UPDATE`), and keeps active sessions signed in during transient DB/network errors with a warning banner (only logs out on explicit revocation/expiry or unconfigured DB).
  - Added `_sa_just_logged_out` flag so immediate post-logout render displays `"You have been signed out safely."` instead of an expiry notice.
- **Top-right profile dropdown menu (`ui/layout.py`):**
  - Replaced the static top-right username badge with a pill-styled **`st.popover`** dropdown menu (closes on outside click, works on desktop, mobile Desktop-site, and mobile) showing avatar header + **`My Profile`** (account info dialog with role, risk profile, UTC→IST dates), **`Settings`**, and **`Logout`** (confirmation dialog with `Cancel`, `Yes, log out`, and `Log out from all devices`, revoking server-side session(s), clearing state/cookie, and redirecting to login). Sidebar `Sign out` reuses the same confirmation dialog.
- **Security audit & vulnerability fixes (`database.py`, `ui/auth.py`, `portfolio_data.py`, `portfolio_refresh.py`, `ui/data.py`, `ui/market_intelligence.py`, `.streamlit/config.toml`, `requirements.txt`, `.github/workflows/portfolio-refresh.yml`):**
  - **Auth & brute-force:** Added server-side sliding-window login/registration rate limiting (`is_auth_rate_limited`, `is_registration_rate_limited`, `record_auth_attempt` with hashed keys), `clear_on_submit=True` on auth forms, dummy bcrypt verification for unknown/oversized (>72-byte) passwords to equalize timing, and removed hardcoded `full_name="Nitesh Singh"` fallback in `init_database()`.
  - **Input, upload & SSRF hardening:** Enforced 10 MB upload cap, ZIP-bomb guard (`<= 50` entries, `<= 50 MB` uncompressed), and `5,000`-row limit in `portfolio_data.py`. Added strict `^\d{1,10}$` validation for MFAPI scheme codes and strict symbol/period allowlists in `ui/data.py` & `portfolio_refresh.py`. Added `_VALID_NAV_ROUTES` allowlist in `dashboard.py` and hid raw exception text from watchlist save warnings.
  - **Streamlit hardening & dependencies:** Enabled explicit `enableXsrfProtection = true`, `enableCORS = true`, `maxUploadSize = 10`, and `gatherUsageStats = false` in `.streamlit/config.toml`. Upgraded `curl-cffi` (`0.14.0 → 0.17.1`, fixes `GHSA-qw2m-4pqf-rmpp` SSRF) and `certifi` (`2025.11.12 → 2026.11.20`, fixes `GHSA-6q48-6c7w-9gw2` compromised CAs) in `.venv`, `requirements.txt`, and `.github/workflows/portfolio-refresh.yml`.

### QA

- `.venv/bin/python -m unittest tests.qa_market_check tests.qa_dashboard_check tests.qa_database_check tests.qa_portfolio_check` — passed, **66 tests** (added tests for non-destructive startup migrations, session create/validate/rotate/revoke lifecycle, hashed rate limiting, dummy-hash timing equalization, cookie session restoration + rotation, transient DB resilience, rate-limited login blocking, top-right popover + logout confirmation revocation, Virtual Portfolio fail-closed behavior, 10 MB/zip-bomb rejection, and invalid MFAPI scheme code rejection).
- `.venv/bin/python -m py_compile *.py ui/*.py tests/*.py`, `tomllib` parse of `.streamlit/config.toml`, `ruby -ryaml` parse of `.github/workflows/portfolio-refresh.yml`, and `git --no-pager diff --check` — passed.
- OSV.dev live dependency scan: confirmed `curl-cffi` and `certifi` advisories cleared; remaining finding is `pillow 13.0.0` (`GHSA-rr9w-vmjp-9cg9`, `ImageMath` DoS, no upstream fix, transitive from Streamlit, unused by StockAgent).
- Headless browser QA (`http://localhost:8506`, temporary preview wrapper deleted afterward): verified login → full `page.reload()` stays logged in on Dashboard; top-right `Nitesh` popover shows `My Profile`, `Settings`, and `Logout`; `My Profile` dialog shows `@nitesh`, role, risk profile, and IST timestamps; `Settings` navigates cleanly; `Confirm logout` dialog opens with `Cancel`/`Yes, log out`/`Log out from all devices`; `Yes, log out` redirects to Login and subsequent `page.reload()` stays logged out; zero horizontal overflow/clipping at `1440×900`, `980×844` (mobile Desktop site), and `390×844`; zero console/runtime errors.

### Unresolved and first next step

- **Platform limitation (documented honestly):** Streamlit Community Cloud does not expose raw HTTP `Set-Cookie: ...; HttpOnly` or custom `CSP`/`HSTS` response headers to app Python code. The `sa_session` cookie uses `SameSite=Lax; Path=/` + `Secure` on HTTPS (opaque token, no `localStorage`), but lacks `HttpOnly` unless fronted by a reverse proxy or migrated to native OIDC.
- **Residual transitive dependency risk:** `pillow 13.0.0` (`GHSA-rr9w-vmjp-9cg9`) has no upstream fix yet; StockAgent does not call `PIL.ImageMath`.
- **Minor UI note:** Streamlit's `st.popover` remains open behind modals/after `Settings` click until dismissed outside.
- **GitHub Actions `Portfolio refresh` (unchanged):** owner still needs to update `STOCKAGENT_USERNAME` secret in GitHub Settings > Secrets and variables > Actions to their 3–32 char `[a-z0-9._-]` login username.
- First next step: after Streamlit Cloud redeploys `main`, sign in once on the hosted app, record a virtual trade, refresh the browser (confirming both login persistence and virtual holding persistence), and verify the top-right profile dropdown and logout confirmation flow.

## 2026-12-21 Virtual Portfolio Refresh prices button & NSE/BSE 2-minute quotes

### Completed

- **Exchange-aware batch price fetcher (`market_data.py`, `ui/data.py`):**
  - Added `latest_prices_by_exchange(items)` batching Yahoo Finance quotes per exchange (NSE `.NS` and BSE `.BO`), checking `5d/5m` intraday candles first with `5d/1d` fallback for missing symbols and a MultiIndex guard for multi-ticker batches.
  - Lowered `live_prices` cache TTL from `3600` seconds (1 hour) to `120` seconds (2 minutes).
  - Added `cached_prices_by_exchange` (`ttl=120`) and uncached `fresh_prices_by_exchange` in `ui/data.py` (never calls global `st.cache_data.clear()`).
- **Virtual Portfolio Refresh prices button (`ui/virtual_portfolio.py`, `ui/layout.py`):**
  - Added **`🔄 Refresh prices`** button next to `🗑️ Clear virtual history` at the top of non-empty Virtual Portfolio views. Fetches fresh uncached NSE/BSE prices for active virtual positions only, stores the UTC refresh timestamp in `virtual_fresh_quotes_at`, formats it as IST in the UI caption/notice, and updates KPIs, sell default price, and Holdings table immediately.
  - Switched all Virtual Portfolio quote lookups to `(symbol, exchange)` keys (so BSE holdings no longer fall back to cost).
  - Added an explicit **`Price source`** column (`"Yahoo Finance"` vs `"Fallback (cost)"`) to the Holdings tab table.
  - Cleared `virtual_fresh_quotes`, `virtual_fresh_quotes_at`, and `virtual_price_notice` when virtual history is cleared and on sign-out (`ui/layout.py`).

### QA

- `.venv/bin/python -m unittest tests.qa_market_check tests.qa_dashboard_check tests.qa_database_check tests.qa_portfolio_check` — passed, **56 tests** (added `test_latest_prices_by_exchange_supports_nse_bse_and_daily_fallback` and `test_virtual_portfolio_refresh_button_updates_prices_and_pnl`).
- `.venv/bin/python -m py_compile *.py ui/*.py tests/*.py` and `git --no-pager diff --check` — passed.

### Unresolved and first next step

- **GitHub Actions `Portfolio refresh` (unchanged):** owner still needs to update `STOCKAGENT_USERNAME` secret in GitHub Settings > Secrets and variables > Actions to their 3–32 char `[a-z0-9._-]` login username.
- First next step: after Streamlit Cloud redeploys `main`, record a virtual paper buy, click **`🔄 Refresh prices`**, and confirm the IST timestamp, `Price source`, and unrealized P&L update cleanly.

## 2026-12-21 Clickable sector cards and Top 10 analysis per sector

### Completed

- **Expanded all 12 sectors to 10 live-verified NSE stocks (`market_data.py`):**
  - Added `SECTOR_BASKETS` covering **12 sectors × 10 stocks** (`120` slots / `115` unique tickers, **100% verified live** against NSE `EQUITY_L.csv`), keeping `SECTOR_TOP_5_BASKETS` as a backwards-compatible Top 5 slice.
  - Replaced missing/renamed tickers (`LTIM` → `OFSS`, `KALPATPOWR` → `NBCC` alongside existing `KPIL`, `SWREL` → `IREDA`).
  - Switched `SYMBOL_TO_SECTOR` and `COMPANY_DISPLAY_NAMES` to `setdefault` so primary sector attribution stays deterministic across dual-theme leaders (`TATAPOWER`, `JSWENERGY`, `COALINDIA`, `SAIL`, `BEML`).
- **Made every sector card genuinely clickable with dedicated Top 10 analysis (`ui/market_intelligence.py`, `ui/layout.py`):**
  - Removed the non-clickable static `"Explore sector →"` HTML label from sector cards.
  - Added a real clickable **`Explore & Analyze Top 10 →`** button on every sector card (turns primary once analyzed) plus a collapsible `Preview Top 5 in <Sector>` expander and overview modal.
  - Added inline `_render_sector_detail_view()` triggered by `st.session_state["selected_sector"]`:
    - `← All 12 Sectors` back button + quick sector switcher dropdown (`Jump to sector`).
    - Styled `.sa-sector-hero` banner with sector accent border, icon badge, and live average 1D % pill.
    - **`✨ Analyze Top 10 in <Sector> (12 factors)`** running `analyse()`, `stock_market_caps()`, and `enrich_stock_recommendations()` for all 10 stocks in that sector (cached per sector in `sector_analysis_cache` / `sector_analysis_timestamps`), rendering ranked cards #1 → #10 with SVG monogram logos, market cap, target, stop-loss, upside/RSI, hold days, confidence %, rationale, `View Details →` candlestick chart modals, and comparison table.
    - **`🔄 Refresh prices`** updating delayed 1D quotes for that sector only.
    - Immediate list of all 10 curated sector stocks with quick Watchlist add picker.
  - Reused `_render_top_stock_cards(..., key_prefix=...)` for both global and sector Top 10 cards.
  - Cleared `selected_sector`, `sector_analysis_cache`, and `sector_analysis_timestamps` on sign-out (`ui/layout.py`).

### QA

- `.venv/bin/python -m unittest tests.qa_market_check tests.qa_dashboard_check tests.qa_database_check tests.qa_portfolio_check` — passed, **54 tests** (added `test_clicking_sector_opens_detail_and_analyzes_top_10` and extended sector basket check to verify 12×10 unique symbols).
- Live NSE `EQUITY_L.csv` verification: `BAD: []`, `UNIQUE TICKERS: 115`, `TOTAL SLOTS: 120`.
- `.venv/bin/python -m py_compile *.py ui/*.py tests/*.py` and `git --no-pager diff --check` — passed.
- Headless browser QA (`http://localhost:8505`, `1440×900`, temporary wrapper removed afterward): confirmed all 12 cards show real clickable `Explore & Analyze Top 10 →` buttons (no static link text), clicking **Defence** opens the hero banner + `← All 12 Sectors` + dropdown + `Analyze Top 10 in Defence (12 factors)` + `Refresh prices` + all 10 Defence stocks (`#1 HAL`–`#10 ASTRAMICRO`), and clicking `← All 12 Sectors` restores the 12-sector grid with zero clipping or console errors.

### Unresolved and first next step

- **GitHub Actions `Portfolio refresh` (unchanged):** owner still needs to update `STOCKAGENT_USERNAME` secret in GitHub Settings > Secrets and variables > Actions to their 3–32 char `[a-z0-9._-]` login username.
- First next step: after Streamlit Cloud redeploys `main`, click into 1–2 sectors (e.g., Defence, Renewable Energy) and click **Analyze Top 10** to verify live Yahoo Finance multi-factor scoring and market caps on the hosted app.

## 2026-12-21 Investment dashboard redesign, separate Stocks/MF tabs, 12 sectors, virtual history reset & responsive polish

### Completed

- **Removed redundant navigation & fixed clipping (`ui/layout.py`):**
  - Deleted the horizontal sticky floating dock (`st-key-floating-dock`) duplicating the sidebar routes.
  - Switched `.market-strip`, `.kpi-strip`, `.sa-overview-grid`, and `.sa-kpi-grid` to intrinsic `repeat(auto-fit, minmax(...))` grids with `box-sizing: border-box` and `overflow-x: clip`, eliminating right-edge clipping on `NIFTY BANK` and captions.
  - Added **mobile "Desktop site" mode (~980px)** responsiveness (`@media (max-width: 1100px)` padding/typography tweaks, slimmer expanded sidebar rule, 2-line `.sa-company` clamping, equal-height desktop/tablet stock & MF cards, and `@media (hover: none) and (pointer: coarse)` 44px touch targets).
  - Removed the empty spacer column in `floating-topbar` and added mobile bottom breathing room so the user avatar never overhangs the rounded top bar at `390px`.
- **Premium motion graphics (`ui/layout.py`):**
  - Added GPU-friendly CSS animations and ambient financial background motifs (floating translucent orbs + minimal inline SVG line-chart/candlestick/wave silhouettes, subtle animated gradient backdrop, `fade-slide-up` card entrance, `badge-pop` % pills, shimmer sweep on active navy-gradient tab card, smooth expander open animation, and `@media (prefers-reduced-motion: reduce)`).
  - Note: Framer Motion is React/JS-only and was intentionally not introduced to preserve the Streamlit/Python/PostgreSQL architecture per `AGENTS.md`.
- **Two completely independent Market Analysis tabs (`ui/market_intelligence.py`):**
  - Replaced the mixed expander layout with two prominent top-level selector cards (`Stocks` / `Mutual Funds`, persisted in `st.session_state["mi_active_tab"]`, active deep navy-blue gradient vs inactive white card).
  - **Stocks tab** (no mutual fund content):
    - **Top 10 Stocks**: explicit scan button, real INR market caps via `stock_market_caps()` (`yf.Ticker.fast_info.market_cap`), 2-column cards with deterministic SVG monogram logos, company name, symbol, price, daily % pill, market cap, sector chip, KPIs (Target, Stop, Upside/RSI, Hold), and **View Details →** button opening `@st.dialog` (6-month interactive ECharts candlestick chart, metrics, rationale, Add to Watchlist).
    - **Sector-wise Top 5 Stocks**: 2-column grid covering all **12 sectors** (`Energy & Power`, `PSU`, `Defence`, `Banking & Financial Services`, `IT & Technology`, `Infrastructure`, `Railway`, `Automobile & EV`, `Healthcare & Pharmaceuticals`, `FMCG`, `Metal & Mining`, `Renewable Energy`) × 5 live-verified NSE tickers (60 stocks; `GMRINFRA` → `GMRAIRPORT`, `TATAMOTORS` → `OLECTRA`). Includes batched `Load live sector prices` (`quick_quote_table()`), expandable Top-5 preview rows with short reasons, and `View All →` `@st.dialog` with quick Watchlist add.
    - Keeps the bounded NSE Stock/ETF screener (`screener_*` keys preserved; auto-expands on global search) and live NSE sector index trends.
  - **Mutual Funds tab** (no stock content):
    - Expanded `CURATED_MUTUAL_FUND_TARGETS` to **26 live-verified Direct Plan Growth schemes** (18 Equity + 4 Debt + 4 Hybrid) mapped via `_MF_BROAD_GROUP`.
    - Added broad category filter (`All`, `Equity`, `Debt`, `Hybrid`), risk-level badges (`Low`/`Moderate`/`Moderate-High`/`High`), asset-class-appropriate scoring & hold horizons, honest `"Check AMC / Groww"` expense ratio placeholder (never fabricated), and **View NAV Chart →** `@st.dialog`.
    - Dedicated MFAPI scheme search (`mf_search_query`, `mf_selected_code`, `mf_show_nav` keys preserved).
- **Virtual Portfolio fresh start & empty state (`schema.sql`, `database.py`, `ui/virtual_portfolio.py`):**
  - Added `app_migrations` table in `schema.sql` and idempotent `_apply_one_time_migrations(conn)` (`clear_virtual_history_2026_12_21`) in `database.py` clearing only `virtual_transactions` and `virtual_positions` once on startup without touching real holdings, market data, analysis, or watchlists.
  - Added user-scoped, parameterized `clear_virtual_portfolio(user_id)` and an in-app `"🗑️ Clear virtual history"` confirmation popover.
  - Rendered a clean `"Start Fresh — No Virtual Trades Yet"` empty state card when virtual positions and transactions are empty (hiding zero-value KPI clutter while keeping the Buy tab accessible).
- **Global search (`ui/layout.py`):** routes to `Market Intelligence` with `mi_active_tab = "Stocks"`.

### QA

- `.venv/bin/python -m unittest tests.qa_market_check tests.qa_dashboard_check tests.qa_database_check tests.qa_portfolio_check` — passed, **53 tests** (added tests for strict Stocks/MF tab separation, removed floating dock, Virtual Portfolio empty state & clear button, user-scoped `clear_virtual_portfolio`, idempotent virtual-only migration, 12 sectors × 5 stocks, `format_market_cap_inr`, and Debt/Hybrid MF categories & risk tags).
- Live MFAPI verification script: **26/26** curated Direct Plan Growth schemes matched (18 Equity + 4 Debt + 4 Hybrid).
- `.venv/bin/python -m py_compile *.py ui/*.py tests/*.py`, `tomllib` check on `.streamlit/config.toml`, and `git --no-pager diff --check` — passed.
- Headless browser visual QA (`http://localhost:8504`, temporary preview wrapper removed afterward):
  - **Desktop `1440×900`:** confirmed floating dock removed, `NIFTY 50`/`SENSEX`/`NIFTY BANK` unclipped, `Stocks` / `Mutual Funds` tab cards switch cleanly with zero cross-tab mixing, Equity/Debt/Hybrid filter works, Top 10 cards + all 12 Sector-wise Top 5 cards render cleanly, `Energy & Power` expands to 5 stocks + `View All →`, and Virtual Portfolio renders the clean empty state card.
  - **Mobile Desktop-site mode `980×844`:** verified zero horizontal overflow (`stMainBlockContainer` right edge `970 <= 980`), 3 index cards across unclipped (`NIFTY BANK` right edge `938px`), tab cards (`311px` each) and 2-column sector cards clean. Fixed minor `#2 HDFC Bank` truncation and uneven card height with 2-line clamping and `min-height: 238px`.
  - **Mobile `390×844`:** verified clean single-column stacking (`380 <= 390`), collapsed sidebar toggle, and fixed the minor avatar bottom overhang inside the topbar glass pill.

### Unresolved and first next step

- **GitHub Actions scheduled refresh (`run 50858223740`):** `DATABASE_URL` connected and `init_database()` passed, then stopped because the `STOCKAGENT_USERNAME` secret format is invalid (must be the 3–32 character `[a-z0-9._-]` StockAgent login username, not an email or full name with spaces).
- First next step: owner updates the `STOCKAGENT_USERNAME` secret in GitHub Settings > Secrets and variables > Actions, then re-runs **Portfolio refresh**. After Streamlit Cloud redeploys `main`, open the live URL on desktop and mobile **Desktop site** mode to confirm the one-time virtual history reset ran cleanly and spot-check live Top 10 / sector quote loading.

## 2026-12-21 GitHub Actions scheduled refresh secret/variable diagnosis

### Completed

- Checked repository Actions metadata (names only; no secret values read):
  - `STOCKAGENT_USERNAME` was stored under **Actions secrets** (`secrets.STOCKAGENT_USERNAME`), while the workflow only read `vars.STOCKAGENT_USERNAME`.
  - `DATABASE_URL` is not configured under **Actions secrets** (only Streamlit Cloud Secrets cannot be read by GitHub Actions).
  - No GitHub Actions **variables** or **environments** are configured.
- Updated `.github/workflows/portfolio-refresh.yml` to read `STOCKAGENT_USERNAME` from either `vars.STOCKAGENT_USERNAME` or `secrets.STOCKAGENT_USERNAME` and updated its preflight error text accordingly.
- After the owner added `DATABASE_URL`, manual run `50857654082` passed preflight (`DATABASE_URL: ***`, `STOCKAGENT_USERNAME: ***`) and stopped with `Portfolio refresh stopped (ValueError).` inside `morning_refresh.py`.
- Updated `morning_refresh.py` to print safe step markers and allowlisted non-secret messages (quoted `DATABASE_URL`, invalid `STOCKAGENT_USERNAME` format, missing account, or missing uploaded Groww statement) without logging any secrets or usernames.

### QA

- `gh api repos/niteshctz25/StockAgent/actions/secrets --jq '{total_count, secrets: [.secrets[].name]}'` — `total_count: 2`, `["DATABASE_URL", "STOCKAGENT_USERNAME"]`.
- `gh api repos/niteshctz25/StockAgent/actions/variables --jq '{total_count, variables: [.variables[].name]}'` — `total_count: 0`, `[]`.
- `gh run view 50857654082 -R niteshctz25/StockAgent --log-failed` — preflight passed; stopped in `morning_refresh.py` with `ValueError`.
- `.venv/bin/python -m py_compile morning_refresh.py` and `git --no-pager diff --check` verified before push.

### Unresolved and first next step

- First next step: re-run **Portfolio refresh** manually after pushing the `morning_refresh.py` diagnostics to capture the exact failing step and resolve it.

## 2026-12-21 Portfolio valuation fix, Top 10 AI screener, live sectors, and auto paper buy

### Completed

- **P&L / valuation corruption fix:** Diagnosed user screenshot showing `Invested ₹582,427`, `Saved portfolio value ₹1,695,518`, and `Unrealized P&L +₹1,113,091 (+191.11%)` across 11 holdings despite the user holding a net loss.
  - Removed the dangerous single-word `possible_symbols` fallback in `portfolio_data.py` and `portfolio_refresh.py`, which mapped holdings like `"Reliance Power Ltd"` → `"RELIANCE"`, `"Indian Oil Corporation Ltd"` → `"OIL"`, `"Adani Total Gas"` → `"TOTAL"`, `"Mirae Asset Global"` → `"GLOBAL"`, and `"Groww Nifty 50 ETF"` → `"GROWW"`.
  - Updated both modules to prefer authoritative **ISIN** first, then exact normalized company name (stripping trailing `Limited`/`Ltd`/`Pvt`/`Private` only when unique).
  - Updated `_map_imported_stock_symbols` in `portfolio_refresh.py` to self-heal previously corrupted saved symbols in PostgreSQL by re-checking ISIN first and rejecting existing symbols whose NSE company name does not match the holding name.
  - Tightened `_resolve_fund_code` in `portfolio_refresh.py` to require matching `DIRECT`/`REGULAR` and `GROWTH`/`IDCW`/`BONUS` tags and higher similarity (`>= 0.94`, margin `>= 0.03`).
  - Updated `portfolio_data.py` to skip summary/total rows (`total`, `grandtotal`, `subtotal`, `portfoliototal`, `nettotal`, `summary`) in both stock and mutual-fund parsers.
  - Updated `save_user_portfolio_import` in `database.py` so re-uploading the exact same Groww statement resets saved holdings back to the statement whenever `refreshed_at IS NOT NULL`.
  - Updated `ui/portfolio.py` messaging to clarify that re-uploading the original statement resets refreshed values back to the Groww export.
- **Top 10 AI-ranked stocks & Top 10 Direct Growth mutual funds (`market_data.py`, `portfolio_refresh.py`, `ui/market_intelligence.py`):**
  - Added `enrich_stock_recommendations()` evaluating 12 technical/market factors (MA20/50/200, golden cross, RSI, MACD, 1M/3M/6M/1Y returns, Bollinger squeeze, volatility, volume ratio) to compute `confidence_pct`, factor-scaled `target_price` & `expected_upside_pct`, ATR-based `stop_loss`, `risk_reward`, `hold_days`, `signal`, and human-readable `why_choose` rationale.
  - Added explicit **"🏆 Top 10 AI-ranked stocks & mutual funds"** section at the top of Market Intelligence: scans 60 liquid NSE large/mid-cap stocks on button click (optionally enriching rationale notes via `enrich_top_picks_with_gemini()` using ONLY public indicators when `GEMINI_API_KEY` is configured), renders table + floating pick cards, and adds one-click Watchlist saving.
  - Added `CURATED_MUTUAL_FUND_TARGETS`, `match_direct_growth_scheme()`, and `rank_top_mutual_funds()` covering 18 curated Indian Direct Plan Growth schemes (verified 18/18 against live MFAPI). Computes real 1M/6M/1Y/3Y CAGR, volatility, 1Y max drawdown, conservative 1Y target NAV, review stop level, hold period, confidence %, and rationale.
  - Enhanced the existing NSE stock & ETF screener table with confidence %, target, stop-loss, upside %, hold days, signal, and rationale.
- **Live NSE Sector & Market Trends (`market_data.py`, `ui/data.py`, `ui/market_intelligence.py`):**
  - Replaced the `"Sector analysis features coming soon!"` placeholder with `sector_index_performance()` fetching 10 NSE sector indices from Yahoo Finance (1D/1M/3M %, Bullish/Neutral/Bearish trend, and 1M bar chart on explicit click, cached 15 minutes).
- **Auto-analyze & buy at live price for Virtual Portfolio (`ui/data.py`, `ui/virtual_portfolio.py`):**
  - Added exchange-aware `live_price_for_exchange(symbol, exchange)` (`.NS` for NSE, `.BO` for BSE, `5d/5m` with `5d/1d` fallback).
  - Added **"⚡ Auto-analyze & buy at live market price"** form at the top of Virtual Portfolio → Buy: user enters symbol, exchange, and number of shares; app fetches live price, runs multi-factor analysis, records the **paper-only** buy automatically (fails closed if live price is unavailable), and displays a floating summary card with executed price, target, stop-loss, hold period, and rationale. Moved the custom-price/date form into an expander right below.
  - Cleared `virtual_last_auto_analysis` on login (`ui/auth.py`) and sign-out (`ui/layout.py`).

### QA

- `.venv/bin/python -m unittest tests.qa_market_check tests.qa_dashboard_check tests.qa_database_check tests.qa_portfolio_check` — passed, 47 tests (including false word-match rejection, symbol self-healing, MF total-row skipping, MF plan/option enforcement, re-import recovery SQL, multi-factor upside scaling, Direct Growth MF matching, Top 10 MF ranking, live sector table, and Virtual Portfolio auto-buy AppTest).
- `.venv/bin/python -m py_compile app.py dashboard.py database.py market_data.py portfolio_data.py portfolio_refresh.py morning_refresh.py ui/__init__.py ui/constants.py ui/auth.py ui/data.py ui/layout.py ui/dashboard_page.py ui/portfolio.py ui/market_intelligence.py ui/virtual_portfolio.py tests/qa_browser_check.py tests/qa_dashboard_check.py tests/qa_database_check.py tests/qa_market_check.py tests/qa_portfolio_check.py` — passed.
- `git --no-pager diff --check` — passed.
- Live MFAPI probe: `Matched 18/18 curated Direct Growth funds`.
- Real NSE `EQUITY_L.csv` collision probe verified the exact removed false matches (`Reliance Power Ltd` → `RELIANCE`, `Indian Oil Corporation Ltd` → `OIL`, `Adani Total Gas` → `TOTAL`, `Groww Nifty 50 ETF` → `GROWW`, `Mirae Asset Global` → `GLOBAL`).
- Live PostgreSQL holdings could not be inspected directly from this environment.

### Unresolved and first next step

- First next step: after Streamlit Cloud redeploys, re-upload the original Groww statement(s) in **My Portfolio** (or run **Refresh prices and run AI analysis**) so corrupted saved prices are overwritten, then verify `Invested`, `Current value`, and `Unrealized P&L` against Groww. If any individual holding still mismatches, check its `Symbol`, `Current price / NAV`, `Invested`, and `Current value` row in **My Portfolio → All holdings**.
- Test the live **Scan Top 10 Stocks**, **Scan Top 10 Mutual Funds**, **Load live sector trends**, and **Auto-analyze & buy (paper)** flows on the redeployed Streamlit Cloud URL.

## 2026-12-21 Site fixes, floating UI, and GitHub live link

### Completed

- Fixed critical Market Intelligence mutual-fund crash (`ui/market_intelligence.py`):
  the real MFAPI list (`https://api.mfapi.in/mf`) returns `schemeCode` and
  `schemeName` (38,157 schemes), not `category`/`returns`/`risk`/`nav`. Replaced
  the broken columns with scheme search, a 50-row result table, latest NAV,
  computed 1M/3M/6M/1Y returns, and `width="stretch"` chart sizing.
- Guarded `nse_universe()` and `stock_candles()` fetches in
  `ui/market_intelligence.py`, flattened MultiIndex candlestick columns, and
  hardened `ui/data.py` (`nse_stock_universe` filtering, 5-day 5m `live_prices`
  window for off-hours quotes, safe MFAPI parsing, removed duplicate branch).
- Fixed invisible login headline (`ui/auth.py`): changed `.auth-story-copy h1`
  from `#ffffff` back to `#0f172a` on the light sky-blue panel, changed
  `.auth-logo-mark` icon to `#ffffff` on blue gradient, muted `:disabled` submit
  buttons (`#CBD5E1`/`#475569`), added 12-character password help tooltip, and
  reserved bottom clearance above the illustration at `1280×712`.
- Added interactive floating UI (`ui/layout.py`, `ui/auth.py`,
  `ui/dashboard_page.py`): frosted-glass top command bar, ambient radial hero
  glow with pulsing cyan IST status dot, floating quote cards with colored top
  accent strips, sticky frosted-glass bottom/top quick-action dock using
  Material icons (`Home`, `Portfolio`, `Virtual`, `Markets`, `Watch`),
  equal-height KPI metric cards (`min-height: 164px`), Dashboard quick-action
  navigation buttons, subtle hover lift transitions, `prefers-reduced-motion`
  support, and mobile (`390×844`) header clearance and stacked dock icons.
- Removed misleading header dropdown chevron and cleared user-scoped session
  keys on sign-out (`ui/layout.py`, `ui/auth.py`).
- Fixed `dashboard.py`: cached `database.init_database()` per URL digest (via
  `@st.cache_resource`) for the real database module so DDL does not re-run on
  every Streamlit rerun, batched Watchlist live price lookups, formatted
  Watchlist timestamps in IST, added Watchlist add/update/remove controls, and
  wired Settings to load/save `full_name` and `risk_profile` via the new
  validated `database.update_user_profile()` helper.
- Hardened `database.py`: added `update_user_profile()` and `FOR UPDATE` row
  locking on `virtual_positions` in `virtual_buy`/`virtual_sell`.
- Hardened `portfolio_data.py` and `ui/portfolio.py`: parsed uploaded CSV/XLSX
  files once, preserved valid uploaded symbols when NSE security master is
  empty, ignored placeholder dash/NA strings in optional fields, rejected
  non-finite prices in `refresh_holding_prices`, split ETFs in a single pass,
  and guarded table rounding/styling against `NaN`/`None`.
- Hardened `ui/virtual_portfolio.py`: batched all active position quotes into
  one `live_prices()` call, guarded deselected exchange, added flash notice +
  `st.rerun()` after trades, defaulted sell price to live price/avg cost,
  unified `"symbol"` key in local fallback, and formatted transaction history
  without exposing raw UUIDs with IST timestamps.
- Fixed flat-price RSI edge case in `market_data.py` (`50.0` neutral when both
  average gain and loss are zero).
- Updated `.env.example` with optional `GEMINI_API_KEY` placeholder and made
  `tests/qa_browser_check.py` cross-platform (no hardcoded Windows paths).
- Removed stray duplicate `_.gitignore` (strict subset of `.gitignore`).
- Added live site link (`https://stockagent-commandcentre.streamlit.app/`) to
  `README.md`, synced `DESIGN_SPEC.md`, and set GitHub repository homepage URL
  and description via `gh repo edit`.

### QA

- `.venv/bin/python -m unittest tests.qa_market_check tests.qa_dashboard_check tests.qa_database_check tests.qa_portfolio_check -v` — passed, 38 tests (expanded with real MFAPI schema test, Watchlist batching/IST test, Settings persistence test, floating dock/quick-action test, `update_user_profile` validation test, `FOR UPDATE` lock test, neutral RSI test, symbol-preservation test, and non-finite price test; isolated `@st.cache_data` between AppTests).
- `.venv/bin/python -m py_compile app.py dashboard.py database.py market_data.py portfolio_data.py portfolio_refresh.py morning_refresh.py ui/__init__.py ui/constants.py ui/auth.py ui/data.py ui/layout.py ui/dashboard_page.py ui/portfolio.py ui/market_intelligence.py ui/virtual_portfolio.py tests/qa_browser_check.py tests/qa_dashboard_check.py tests/qa_database_check.py tests/qa_market_check.py tests/qa_portfolio_check.py` — passed.
- `.venv/bin/python -c "import tomllib, pathlib; tomllib.loads(pathlib.Path('.streamlit/config.toml').read_text(encoding='utf-8')); print('config.toml OK')"` — passed.
- `git --no-pager diff --check` — passed.
- Live browser visual QA on `http://localhost:8503` (login page): verified dark `#0f172a` headline contrast, white logo mark bars, muted disabled button state, zero illustration overlap at `1280×712`, Create Account password tooltip, and zero horizontal overflow on `390×844` mobile.
- Live browser visual QA on `http://localhost:8504` (synthetic authenticated preview): verified floating glass top bar, pulsing cyan hero dot, live Yahoo Finance index cards, `"Paper only"` label, centered Material-icon floating dock with zero overlap, sidebar Sign out clearance at `900px`, mobile header clearance, and real MFAPI scheme count (`50 of 38,157 matching scheme(s)`). Updated mobile dock to stack icons over labels and added `min-height: 164px` on KPI cards after inspection. Note: the sandbox browser preview returned HTTP 403 on lazy Streamlit static JS/CSS chunks from the external scratch path (`Selectbox`/`DataFrame` CSS), whereas Streamlit Cloud serves directly from the repo root.
- Live API probes: MFAPI returned 38,157 schemes (`schemeCode`, `schemeName`, `isinGrowth`, `isinDivReinvestment`), NSE master returned 2,668 rows, Yahoo Finance returned NIFTY 50, SENSEX, and NIFTY BANK quotes.
- Live PostgreSQL connection and hosted GitHub Actions refresh were not executed in this environment (secrets are private to the owner).

### Unresolved and first next step

- First next step: verify the automatic Streamlit Community Cloud redeploy of `https://stockagent-commandcentre.streamlit.app/` after pushing to `origin/main`, and confirm `DATABASE_URL` secret + `STOCKAGENT_USERNAME` variable are set in GitHub Actions (**Settings > Secrets and variables > Actions**) so scheduled weekday refreshes stop failing preflight.
- Re-check the two latest micro-polish CSS tweaks (mobile stacked dock labels and `min-height: 164px` KPI cards) on the live Streamlit Cloud deployment (no 403 chunk issues there).

## 2026-12-20 Scheduled refresh workflow diagnostics

### Completed

- Investigated GitHub Actions run `49678827527` and later scheduled failures.
  Logs show `DATABASE_URL`, `STOCKAGENT_USERNAME`, and `GEMINI_API_KEY` were
  empty; the refresh stopped before connecting to PostgreSQL. The failure is
  missing GitHub Actions configuration, not the Node.js deprecation warning.
- Updated `.github/workflows/portfolio-refresh.yml` to check the required
  `DATABASE_URL` secret and `STOCKAGENT_USERNAME` variable before Python setup
  or dependency installation, with a direct Settings path in its error.
- Updated `actions/checkout` to v5 and `actions/setup-python` to v6, both
  Node.js 24 releases, to remove the Node.js 20 deprecation warning.
- Documented scheduled-refresh setup in `README.md`. `GEMINI_API_KEY` is
  optional and only needed for AI screening; the database URL and account
  username must be set in GitHub Actions, not only Streamlit Cloud Secrets.

### QA

- `python -m unittest tests.qa_market_check tests.qa_dashboard_check tests.qa_database_check tests.qa_portfolio_check` — passed, 30 tests.
- `python -m py_compile app.py dashboard.py database.py market_data.py portfolio_data.py portfolio_refresh.py morning_refresh.py ui\__init__.py ui\constants.py ui\auth.py ui\data.py ui\layout.py ui\dashboard_page.py ui\portfolio.py ui\market_intelligence.py ui\virtual_portfolio.py tests\qa_browser_check.py tests\qa_dashboard_check.py tests\qa_database_check.py tests\qa_market_check.py tests\qa_portfolio_check.py` — passed.
- `.github/workflows/portfolio-refresh.yml` parsed successfully with PyYAML.
- The workflow's Bash preflight returned exit 1 and named both missing settings
  when blank, and exit 0 with dummy non-secret values.
- `git --no-pager diff --check` — passed.
- Cannot verify a live scheduled refresh until the owner configures the GitHub
  Actions secret and variable; no secret values were accessed or changed.

### Unresolved and first next step

- First next step: add `DATABASE_URL` under repository Actions secrets and
  `STOCKAGENT_USERNAME` under Actions variables; then run the workflow manually.
  Add `GEMINI_API_KEY` only when AI screening is required.
- The initial GitHub log shows missing required configuration; the action
  version warning is separate and addressed by the workflow update.

## 2026-12-13 Sky-blue dashboard redesign and QA organization

### Completed

- Updated `.streamlit/config.toml` to the light sky-blue palette and restyled
  the split-screen sign-in to use pale blue artwork and a white sign-in panel.
  Existing database-backed sign-in and account creation remain unchanged; no
  fake remember-me or password-reset controls were added.
- Added `market_index_quotes()` in `market_data.py`. The dashboard now displays
  NIFTY 50, SENSEX, and NIFTY BANK quotes from Yahoo Finance, cached for five
  minutes, with daily change and data date. Unavailable data is labeled instead
  of replaced with static sample prices or an unsupported market-open status.
- Reworked the authenticated dashboard to use the signed-in user's saved
  Groww holdings and separate virtual paper-trading summaries. Portfolio data
  remains user-scoped, and virtual positions are not mixed with real holdings.
- Reduced sidebar navigation to Dashboard, My Portfolio, Virtual Portfolio,
  Market Intelligence, Watchlist, and Settings. Stock/ETF research and mutual
  fund performance remain under Market Intelligence; saved portfolio holdings
  use internal All holdings, Stocks, ETFs, and Mutual funds tabs.
- Connected global search to Market Intelligence without starting a scan until
  the user explicitly clicks the scan button. Replaced the placeholder AI
  response dialog with navigation to the saved portfolio analysis.
- Split the former monolithic `dashboard.py` into focused `ui/` modules:
  `auth.py`, `layout.py`, `data.py`, `dashboard_page.py`, `portfolio.py`,
  `market_intelligence.py`, and `virtual_portfolio.py`. `dashboard.py` now
  handles configuration, authentication gating, and route dispatch.
- Grouped QA scripts in `tests/`; kept `app.py` and the small `dashboard.py`
  router at the repository root as the Streamlit entry points.
- Added focused quote-shape/missing-data tests and updated dashboard AppTests
  for search routing and explicit scans.
- Committed the restructuring as `0ede656` and pushed it to `origin/main`.

### QA

- `python -m unittest tests.qa_market_check tests.qa_dashboard_check tests.qa_database_check tests.qa_portfolio_check` — passed, 30 tests.
- `python -m py_compile app.py dashboard.py database.py market_data.py portfolio_data.py portfolio_refresh.py morning_refresh.py ui\__init__.py ui\constants.py ui\auth.py ui\data.py ui\layout.py ui\dashboard_page.py ui\portfolio.py ui\market_intelligence.py ui\virtual_portfolio.py tests\qa_browser_check.py tests\qa_dashboard_check.py tests\qa_database_check.py tests\qa_market_check.py tests\qa_portfolio_check.py` — passed.
- `.streamlit\config.toml` parsed successfully with Python `tomllib`.
- `git --no-pager diff --check` — passed.
- Browser screenshot QA was not run; authenticated live PostgreSQL behavior
  remains unverified because the local psycopg/libpq runtime is blocked by
  Windows Application Control.

### Unresolved and first next step

- ETF classification within Groww stock exports is heuristic (name/symbol
  matching for ETF/BEES); unmatched ETFs may remain in Stocks. The importer
  does not add or rewrite asset types in saved holdings.
- Yahoo Finance quotes may be delayed or unavailable; no NSE holiday calendar
  is used to label market-open status.
- First next step: run the app on its hosted environment and visually verify
  the authenticated dashboard and saved portfolio tabs with a test account.
  Do not use real account credentials or holdings for screenshots.

## 2026-12-13 Streamlit CPU throttle mitigation

### Completed

- Removed the sidebar's 60-second clock-only fragment and global cache-clearing
  refresh button from `dashboard.py`. The sidebar now directs users to My
  Portfolio for actual price/report refreshes.
- Made stock, ETF, and Market Intelligence scans explicit. Scan sizes are
  limited to 50/100/200 symbols, and scan results persist in the current
  Streamlit session instead of repeating analysis on unrelated reruns.
- Added `qa_dashboard_check.py` to verify that stock analysis happens only
  after a scan click, remains bounded in Market Intelligence, and does not
  repeat when another widget changes.
- Updated `README.md`, `DESIGN_SPEC.md`, and the project-reference guide to
  reflect the current refresh and screener behavior.
- Committed as `fab8d29` and pushed to `main`.

### QA

- `py -3 qa_dashboard_check.py` — passed, 2 AppTest-based dashboard tests using
  a stubbed database and market data.
- `py -3 qa_market_check.py` — passed, 4 tests.
- `py -3 qa_portfolio_check.py` — passed, 9 tests.
- `py -3 qa_database_check.py` — passed, 11 mocked database tests.
- `py -3 -m py_compile app.py dashboard.py database.py market_data.py portfolio_data.py portfolio_refresh.py morning_refresh.py qa_dashboard_check.py` — passed.
- `git --no-pager diff --check` — passed.
- Local Streamlit agent API health check returned `ok`; initial app interaction
  returned `status: ready` and rendered the expected database-unavailable login.
  Authenticated routes could not be checked on the local server because the
  psycopg/libpq import is blocked by Windows Application Control.

### Unresolved and first next step

- The hosting warning explicitly reports CPU throttling; it does not indicate a
  database-storage quota issue. The precise source of the earlier CPU use
  cannot be confirmed without Streamlit Cloud resource logs.
- First next step: wait for Streamlit Cloud to deploy `fab8d29`, let the
  displayed cooldown expire, then check whether CPU throttling recurs.
- If it recurs, inspect Streamlit Cloud resource logs and consider whether
  other users or repeated portfolio-refresh actions contribute. No live Cloud
  deployment or PostgreSQL workload was tested in this session.

## 2026-12-13 Groww portfolio imports and AI refresh

### Completed

- Added `portfolio_data.py` to parse Groww stock and mutual-fund CSV/XLSX
  statements with title rows, map stock ISINs to NSE symbols, calculate local
  P&L, and validate AI recommendations. Uploading one asset type does not
  replace the other user's saved import.
- Replaced the old single-file importer on My Portfolio and Mutual Funds with
  multi-file, explicit import/replace controls, separate holdings tables,
  statement and refresh timestamps, portfolio totals, and local profit/loss.
  Imports are stored by authenticated `user_id`; private workbook filenames
  and holdings rows are not logged.
- Added `portfolio_imports` and `portfolio_ai_reports` persistence, report
  history, refreshed snapshots, and 1M/2M/3M/6M/1Y target storage. Market
  refresh and AI report generation run only after an explicit manual action or
  the scheduled GitHub Actions runner.
- Added `market_data.py` with NSE symbol lookup, daily technical indicators,
  intraday measures, latest stock prices, and a Nifty benchmark. The AI payload
  is built from a whitelist of instrument names/symbols and public market
  indicators; it excludes quantities, cost basis, portfolio values, P&L, and
  account identifiers. The UI clearly labels estimates and new-stock ideas as
  informational research, not buy instructions.
- Added `portfolio_refresh.py`, `morning_refresh.py`, and
  `.github/workflows/portfolio-refresh.yml` for manual refreshes and weekday
  08:30/09:30 IST schedules. Yahoo prices and MFAPI NAV refreshes are persisted
  when available; market/NAV/Gemini failures are reported without discarding a
  successfully saved portfolio refresh.
- Removed unused app-wide Groww API/TOTP sync code and its dependencies and
  removed Groww secret placeholders from `.env.example`. The app currently
  accepts user-uploaded statements only; do not add shared Groww credentials.
- Added focused parser, P&L, AI payload, refresh fallback, report persistence,
  and market-data regression checks. Updated the market tests to target
  `market_data.py`.
- Published the implementation in commit `45487cb`. Integrated the unrelated
  remote Dev Container commit `39092db` without overwriting it, pushed the
  merge as `dd40e67`, and verified that `origin/main` matches `dd40e67`.

### QA

- `py -3 -m py_compile app.py dashboard.py database.py market_data.py portfolio_data.py portfolio_refresh.py morning_refresh.py qa_market_check.py qa_database_check.py qa_portfolio_check.py` — passed.
- `py -3 qa_portfolio_check.py` — 9 tests passed, including synthetic stock and mutual-fund XLSX layouts, 1Y market-return/target validation, restricted AI payload, quote-refresh fallback, and Gemini failure behavior.
- `py -3 qa_market_check.py` — 4 tests passed, including single- and multi-symbol price-history inputs and 1Y return calculation.
- `py -3 qa_database_check.py` — 11 mocked database tests passed, including user-scoped imports and persistence of 1Y targets.
- `git --no-pager diff --check` — passed before final handoff.
- `py -3 -m pip install --dry-run --ignore-installed -r requirements.txt` — passed for the local Python 3.12 environment; no packages were installed.
- Python 3.14 Linux workflow-wheel dry run — passed for pandas, NumPy, yfinance, requests, psycopg, python-dotenv, and bcrypt:
  `py -3 -m pip install --dry-run --ignore-installed --no-deps --only-binary=:all: --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 --python-version 3.14 --implementation cp --abi cp314 pandas==2.3.3 numpy==2.5.5 yfinance==0.2.66 requests "psycopg[binary,pool]" python-dotenv bcrypt`.
- Streamlit `AppTest` smoke check — 0 uncaught exceptions; six login inputs and the expected database-unavailable alert rendered. Dotenv, database URL, and Gemini API key were disabled for this check.
- Both previously supplied Groww XLSX statements parsed locally as their expected asset types, with finite totals; the check emitted no holding values and made no network request.
- No live PostgreSQL connection, PostgreSQL import, hosted GitHub Action, or Gemini API request was run. The local psycopg driver remains blocked by Windows Application Control/libpq, so authenticated UI behavior and hosted schema migrations remain unverified.
- Streamlit Cloud deployment after the push has not been checked. The scheduled
  workflow is present on `main` but cannot refresh until its private secrets
  and username variable are configured.

### Unresolved and first next step

- First next step: validate hosted schema initialization and import/report isolation with two test accounts. The local psycopg runtime remains blocked by Windows Application Control/libpq; do not share the database URL.
- After DB isolation passes, upload each statement to its corresponding test account and compare the local P&L with the source sheet. Yahoo prices can be delayed and are not live Groww valuations; mutual funds use the latest available MFAPI NAV.
- The scheduled workflow has not been run. After account isolation passes, privately set `DATABASE_URL` and `GEMINI_API_KEY` as GitHub Actions secrets and `STOCKAGENT_USERNAME` as a repository variable, then manually dispatch the workflow. GitHub scheduled runs may be delayed.
- The AI report currently uses held-vs-candidate status and public market indicators, not the user's saved watchlist intent, risk profile, or past decisions. It does not claim learned behavioral personalization. Decide whether derived behavioral data may be included while retaining the approved no-position-amounts policy.
- No real workbook values were included in tests or sent to Gemini.

## Current Architecture

- Entry point: `app.py`
- UI and route logic: `dashboard.py`
- PostgreSQL data access: `database.py`
- PostgreSQL schema: `schema.sql`
- Authentication: database-backed bcrypt user accounts; optional bootstrap credentials use `APP_USERNAME` / `APP_PASSWORD`
- Database configuration: `DATABASE_URL` or `POSTGRES_URL` from environment variables or Streamlit secrets
- Market prices: Yahoo Finance
- Mutual-fund NAV: MFAPI
- Real holdings: user-uploaded Groww export; live Groww API sync is disabled
- Current run mode: Streamlit single-page application using `st.session_state.active_nav`
- Recommended hosting: GitHub source repository, Streamlit Community Cloud app, and managed PostgreSQL (provider-neutral; Neon is the suggested starting point)

## 2026-12-13 Streamlit Python 3.14 deployment fix

### Completed

- Updated `requirements.txt` to `pandas==2.3.3`, `pyarrow==23.0.1`, and
  `curl-cffi==0.14.0` to address the Cloud log's Python 3.14.11 dependency
  build failures.
- Updated `project_reference/DESIGN_AND_IMPLEMENTATION.md` and
  `project_reference/README.md` with the dependency fix, current deployment
  verification status, and public-signup/Groww warning.
- Committed as `d060daa` and pushed to `origin/main`. `git ls-remote` reported
  the same commit as local `HEAD`; worktree was clean.

### QA

- `py -3 -m py_compile app.py dashboard.py database.py qa_database_check.py qa_market_check.py` — passed.
- `py -3 qa_database_check.py` — 9 tests passed.
- `py -3 qa_market_check.py` — 3 tests passed.
- `py -3 -m pip install --dry-run --ignore-installed -r requirements.txt` — passed for local Python 3.12.
- `py -3 -m pip install --dry-run --ignore-installed --no-deps --only-binary=:all: --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 --python-version 3.14 --implementation cp --abi cp314 pandas==2.3.3 numpy==2.5.5 pyarrow==23.0.1 curl-cffi==0.14.0` — passed; all four compiled packages resolved to CPython 3.14 Linux wheels.
- `git --no-pager diff --cached --check` — passed before commit.
- `git ls-remote origin refs/heads/main` — returned
  `d060daad23d4affa766742292979f25d51d2aa43`, matching local `HEAD`.
- `git status --short --branch` — `## main...origin/main` (clean) before this
  handoff update.
- Public URL fetch — unable to verify app startup because it redirected to
  Streamlit's app-auth path and then exceeded the fetch tool's redirect limit.

### Unresolved and first next step

- Cloud rebuild and startup remain unverified. First, inspect the latest
  Streamlit Community Cloud build logs for the deployment triggered by
  `d060daa`; if it succeeds, verify schema initialization and test two-account
  isolation.
- The app is accessible by URL with public sign-up. Keep app-wide `GROWW_*`
  credentials unset until sync access is restricted to an approved owner.

## 2026-12-13 PostgreSQL persistence flow and QA

### Completed

- Hardened `database.py` user-owned operations: UUID/symbol/finite numeric
  validation, database-column amount bounds, transaction-date parsing, and
  ownership checks for linked analysis and portfolio snapshot IDs.
- Added a process-shared psycopg connection pool (1–5 connections, 10-second
  checkout timeout). Multi-write helpers use explicit transactions.
- `finish_refresh_run` now updates only the matching user’s run. Its dashboard
  caller uses the updated signature and records zero changed records rather
  than claiming a market-data refresh updated one record.
- Watchlist upsert plus its `WATCH` action now share a transaction; removed
  duplicate dashboard action writes.
- Virtual BUY/SELL now persist the transaction, active-position change, and
  user action atomically. Linked analysis IDs are stored on actions. Failed
  action persistence rolls back the transaction.
- Repeated identical Groww sync snapshots are deduplicated. Groww API sync and
  uploaded export paths both attempt user-scoped snapshot persistence and show
  a warning if it fails.
- Database errors in the dashboard virtual summary, watchlist, and virtual
  portfolio are logged and surfaced without returning misleading zero/empty
  success states.
- Added `qa_database_check.py` for database-helper behavior without a live
  PostgreSQL connection. Documented the current architecture and data flow in
  `project_reference/DESIGN_AND_IMPLEMENTATION.md`.
- Updated `requirements.txt` to `pandas==2.3.3`, `pyarrow==23.0.1`, and
  `curl-cffi==0.14.0` after the hosted logs showed Python 3.14.11 and old
  compiled dependencies without supported wheels.
- Pushed implementation commit `a8e989d` to `origin/main`; later commits
  synchronized the required project records. The latest hosted dependency fix
  is recorded in the section above.

### QA

- `py -3 -m py_compile app.py dashboard.py database.py qa_database_check.py qa_market_check.py` — passed.
- `py -3 qa_database_check.py` — 9 focused mocked-database tests passed,
  including pool initialization, transaction rollback, and linked-record
  user isolation.
- `py -3 qa_market_check.py` — 3 market-helper tests passed.
- `git --no-pager diff --check` — passed.
- Pylance syntax checks for `database.py`, `dashboard.py`, and
  `qa_database_check.py` — no syntax errors.
- Pylance `checkSignatureCompatibility` on `finish_refresh_run` — its one
  call site is compatible.
- Pool configuration probe:
  ```powershell
  $env:PYTHON_DOTENV_DISABLED = '1'; py -3 -c "from psycopg_pool import ConnectionPool; pool = ConnectionPool(conninfo='postgresql://localhost/test', min_size=1, max_size=5, timeout=10, kwargs={'autocommit': True}, open=False); pool.close(); print('psycopg_pool configuration OK; no connection opened')"
  ```
  — blocked before pool creation: no `psycopg_c`, Windows Application
  Control blocked the binary DLL, and `libpq` was unavailable. No database
  connection was opened.
- These checks do not connect to PostgreSQL. The local psycopg import remains
  blocked by the Windows Application Control/libpq issue documented below.
- Hosted URL check: `https://stockagent-commandcentre.streamlit.app/` displayed
  “Your app is waking up!” instead of StockAgent. An anonymous
  `curl.exe -sS -I --max-redirs 0 https://stockagent-commandcentre.streamlit.app/`
  request returned HTTP 303 to Streamlit's app-auth path. Owner-only Cloud build
  logs were subsequently provided by the user. They confirm Python 3.14.11,
  failure building `pyarrow==16.1.0` with `ModuleNotFoundError: pkg_resources`,
  then pip fallback trying to build `pandas==2.2.3` from an sdist.
- PyPI metadata confirms `pandas==2.3.3` and `pyarrow==23.0.1` each publish
  CPython 3.14 Linux wheels. Streamlit 1.68.0 accepts these versions.
- `py -3 -m pip install --dry-run --ignore-installed -r requirements.txt` —
  passed for the local Python 3.12 environment; this resolved the new pandas
  and PyArrow wheels without installing them.
- Python 3.14 Linux wheel dry-run — passed; all four compiled runtime
  dependencies resolved to CPython 3.14 Linux wheels:
  ```powershell
  py -3 -m pip install --dry-run --ignore-installed --no-deps --only-binary=:all: --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 --python-version 3.14 --implementation cp --abi cp314 pandas==2.3.3 numpy==2.5.5 pyarrow==23.0.1 curl-cffi==0.14.0
  ```
- `py -3 -m py_compile app.py dashboard.py database.py qa_database_check.py qa_market_check.py` — passed after the dependency update.
- `py -3 qa_database_check.py` — 9 tests passed; `py -3 qa_market_check.py` —
  3 tests passed.

### Unresolved and first next step

- The dependency fix is not yet verified by a completed Cloud rebuild. First,
  check the app logs after the pushed requirements change; after it starts,
  confirm schema initialization and test two-account isolation. The reported
  `DATABASE_URL` secret was not read, exposed, or tested.
- PostgreSQL RLS is not enabled, so isolation currently relies on scoped helper
  queries and their ownership checks.
- Public sign-up users can reach Groww sync code that reads application-global
  `GROWW_*` secrets. If those are configured, users could see the same Groww
  account's holdings. Do not configure Groww credentials for the public app
  until Groww access is restricted to an approved owner account.
- `build_user_ai_context` is present, but AI recommendations are not wired to
  it: 3M/6M/1Y targets are not being generated/persisted by the UI and target
  outcomes are not compared against `price_history`.

## 2026-12-13 Local stock-search QA

### Completed

- Started the local app at `http://127.0.0.1:8503` with `PYTHON_DOTENV_DISABLED=1`
  and database/Groww environment variables blank. The server was left running
  for the user to inspect; this run did not load `.env` or connect to a
  database or brokerage account.
- Fixed technical analysis crashing when Bollinger-band values were scalars.
- Fixed stock and ETF symbol search applying the scan limit before filtering.
  Market Intelligence now also uses its search query before analysis.
- Added `qa_market_check.py` with deterministic tests for market analysis and
  symbol filtering.
- Verified the public NSE universe returned 2,648 symbols. Searching for
  `RELIANCE` now finds it even though it is outside the first 200 symbols.
  Yahoo Finance analysis returned rows for RELIANCE and TCS dated 2026-12-11.

### QA

- `py -3 -m py_compile app.py dashboard.py database.py qa_browser_check.py qa_market_check.py` — passed.
- `py -3 qa_market_check.py` — 3 tests passed.
- `Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8503/'` — HTTP 200.
- `AppTest.from_file('app.py').run(timeout=30)` — zero uncaught exceptions;
  expected database-configuration alert shown. Streamlit emitted its expected
  bare-mode `ScriptRunContext` warning.
- `py -3 -c "import psycopg; print('psycopg import OK')"` — failed: no
  `psycopg_c`, Windows Application Control blocked the binary DLL, and
  `libpq` was not installed.
- Live market helper check — NSE universe loaded; RELIANCE search succeeded;
  Yahoo analysis returned 2 symbols. This tests public market data, not private
  holdings.

### Unresolved and next step

- Personal holdings were not accessed. The local process deliberately had no
  database or Groww credentials; the app correctly blocks sign-up/sign-in
  without PostgreSQL. To test your own portfolio, configure your database and
  optional Groww credentials locally without sharing them in chat, then test
  through the authenticated app.
- The displayed PostgreSQL sign-in error is expected for this local run:
  dotenv loading and database/Groww environment variables were explicitly
  disabled, and the installed PostgreSQL driver cannot import under the
  current Windows policy.
- The browser UI was not navigated because Chrome was reporting active user
  input. The local server remains available at `http://127.0.0.1:8503`.
- The stock-search fixes and QA script are included in the 2026-12-13 update to
  `main`.

## 2026-12-12 Hosting request and deployment blocker

### Completed

- The user approved creating a public Streamlit Community Cloud deployment from
  `niteshctz25/StockAgent` and asked for help choosing/configuring the database.
- Confirmed the source is on `main` and pushed to `origin/main`. The local
  `.streamlit` folder contains only `config.toml`; no Streamlit secrets file is
  present. The real `.env` was not read.
- No Streamlit app or managed database was created. Chrome reported active
  user input when opening a new tab; after re-observing and retrying, the
  action was interrupted again. Browser actions were stopped.
- No database URL, password, API key, or other credential was requested or
  transferred.

### QA

- `git status --short --branch` — clean `main` tracking `origin/main` before
  starting the hosting flow.
- Prior Python compilation and focused login browser QA results remain recorded
  in the GitHub release section below.

### Unresolved and next step

- First, resume when Chrome is available: open Streamlit Community Cloud,
  authorize GitHub directly if prompted, create an app from repository
  `niteshctz25/StockAgent`, branch `main`, entry point `app.py`.
- PostgreSQL is not configured in the project workspace. Neon is the
  recommended starting provider, but account creation, provider authentication,
  and any legal agreements must be completed by the user. The user must enter
  the resulting `DATABASE_URL` directly in Streamlit Cloud Secrets; do not
  paste or send that value in chat.
- Without `DATABASE_URL`, the hosted login remains fail-closed and sign-up and
  sign-in are disabled. After configuring the secret, verify app startup,
  schema initialization, registration, sign-in, and user isolation.

## 2026-12-12 GitHub release preparation and final QA

### Completed

- Initialized a local Git repository on `main` in preparation for the requested
  public release and created source commit `54b2cf6` (`Prepare StockAgent
  public release`).
- Created the public GitHub repository
  `https://github.com/niteshctz25/StockAgent`, configured it as `origin`, and
  pushed `main`. Remote `main` was verified against local `HEAD` after the
  push. The real `.env` was not read or included.
- Verified `.env`, Streamlit secrets, the blocked local environment, and QA
  screenshots are excluded by `.gitignore`. Only `.env.example` is staged as
  configuration guidance; the real `.env` was not read or added.
- Re-ran Python compilation after removing the hard-coded bootstrap username.
- The first browser-QA attempt could not connect because the temporary app
  server was not running. Started the QA server, confirmed HTTP 200, reran the
  browser checks successfully, and stopped the temporary server.
- Earlier attempts were interrupted by active Chrome use. On the user's
  follow-up request, repository creation and push completed through the signed-in
  GitHub UI and existing Git credential helper. No password or token was
  requested in chat.
- `git status --short --branch` confirmed a clean `main` tracking
  `origin/main`.

### QA

- `py -3 -m py_compile app.py dashboard.py database.py qa_browser_check.py` —
  passed.
- `py -3 qa_browser_check.py` — first attempt returned
  `ERR_CONNECTION_REFUSED` because port 8503 had no server; after starting the
  server, the retry passed all checks: login copy, desktop split, illustration,
  accessible illustration name, tabs and equal tab widths, database fail-closed
  state, account fields, mobile overflow, page errors, and console errors.
- `Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8503/'` — HTTP
  200 while the temporary QA server was running.
- `git check-ignore -v .env .streamlit/secrets.toml .venv.blocked qa_login.png
  qa_login_create_account.png qa_dashboard.png` — confirmed all six paths are
  ignored.
- `git push --set-upstream origin main` — passed; created remote branch
  `main`.
- `git ls-remote origin refs/heads/main` — matched local `HEAD` at
  `14129d3392164a38517a290fe816b08491329432`.
- The temporary Streamlit QA server was stopped after testing.

### Unresolved and next step

- GitHub publication is complete at
  `https://github.com/niteshctz25/StockAgent`; the repository is public and
  `main` is pushed.
- Next: deploy through Streamlit Community Cloud, add the PostgreSQL URL only
  in host-managed Secrets, and test schema initialization, registration,
  sign-in, and user isolation. No cloud deployment or live database test has
  been performed.

## 2026-12-12 Login implementation, QA, and hosting target

### Completed

- Implemented the active split-screen sign-in/create-account gate in
  `dashboard.py`; `app.py` continues to run this dashboard entry point.
- Preserved the supplied `project_reference/assets/LoginPage.png` as the visual
  source of truth. Matched the two equal-width full-height panels, navy brand
  area, white account form, blue bar-chart marks, copy, labels, and primary
  action.
- Added `static/login-illustration.svg`, a transparent cyan analyst and rising
  market graphic. Added its reference copy under `project_reference/assets/`.
- Corrected the tab CSS to use the rendered tab roles and made both tabs equal
  width. Removed the top inset before the full-bleed split screen and adjusted
  the right-side form width to the reference proportions.
- Kept sign-in and account creation disabled when PostgreSQL is unavailable;
  invalid or absent database access does not grant a local/shared-password
  session.
- Updated `qa_browser_check.py` to wait for Streamlit's first render, assert
  login copy/layout/illustration/tab/form/mobile behavior, and exit nonzero on
  failures.
- Updated `README.md`, `DESIGN_SPEC.md`, and the `project_reference/` handoff
  to record the active design and the recommended hosting path.
- Prepared public-repository hygiene: ignored local blocked environments and
  QA screenshots, and removed the personal bootstrap username default. A
  bootstrap account now requires both explicit `APP_USERNAME` and
  `APP_PASSWORD` settings.
- Hosting direction: GitHub for source, Streamlit Community Cloud for the
  Streamlit runtime, and a managed PostgreSQL service such as Neon. Vercel is
  not the target for the native Streamlit server. The app remains portable
  through the standard PostgreSQL URL and host-managed secrets.

### QA

- `py -3 -m py_compile app.py dashboard.py database.py qa_browser_check.py` —
  passed.
- `py -3 qa_browser_check.py` — passed: complete login copy, equal desktop
  split, illustration loaded, equal-width segmented tabs, all create-account
  fields, no mobile horizontal overflow, no page errors, and no console errors.
- Streamlit `AppTest` smoke check — no uncaught app exception; the expected
  PostgreSQL-unavailable alert rendered. The command emitted Streamlit's
  expected bare-mode `ScriptRunContext` warning.
- Browser check of `http://127.0.0.1:8503` — app health returned `ok`; the page
  rendered. PostgreSQL authentication was not verified.
- Agent API check using
  `py -3 -m streamlit run app.py --server.headless=true --server.address=127.0.0.1 --server.port=8765 --server.enableAgentApi=true`
  — health `ok`, API `available`, interaction `ready`, zero app exceptions,
  and both auth forms were present.
- Type check — skipped because neither `ty` nor `mypy` is installed; no
  packages were added.
- `py -3 -c "import psycopg; print('psycopg import OK')"` — blocked locally:
  no `psycopg_c`, Windows Application Control blocked the binary DLL, and
  `libpq` was not installed. This fails before any PostgreSQL network attempt.
- Temporary QA servers on ports 8503 and 8765 were stopped after verification.
  Windows logged a `ConnectionResetError` while the test processes were being
  stopped; browser and agent API checks had completed successfully beforehand.

### Unresolved and next step

- Live sign-up, sign-in, and user-isolation checks remain blocked by the local
  PostgreSQL driver. First use an administrator-approved `psycopg` binary or
  `libpq`, or validate the deployment runtime's driver import. Then configure
  `DATABASE_URL` in Streamlit Community Cloud Secrets, initialize the schema,
  and test registration/sign-in/isolation against the managed database.
- No cloud deployment or real database test has been performed. Do not send
  database credentials in chat or commit them.
- Groww credentials and real-holdings sync remain unverified.

Older session notes below preserve chronology; this section is authoritative
when a historical status conflicts with the latest implementation.

## 2026-12-12 Session Summary (historical)

### Persistent reference update rule

- Added a standing requirement in `AGENTS.md`: every project implementation
  session must update the root handoff and the consolidated
  `project_reference/DESIGN_AND_IMPLEMENTATION.md`; refresh its design sections
  when visual behavior changes.
- Updated `project_reference/README.md` to make the synchronization rule
  explicit.
- QA: documentation reviewed; no runtime behavior changed.
- Next step: follow this rule for all subsequent project changes and record
  exact QA outcomes in both the root handoff and reference guide.

### Reference backup session

Completed:

- Added the self-contained `project_reference/` folder for future handoff and
  backup, including a consolidated design/implementation guide and copies of
  both supplied login artwork SVGs.
- Recorded the latest split-screen sign-in/create-account design, dashboard
  layout, palette, key dimensions, implementation state, security constraints,
  blockers, and QA checklist.
- No runtime app code or login behavior changed in this session.

QA:

- Reviewed current entry point, active dashboard state, database module, status
  file, and both source SVG assets before documenting.
- No runtime QA was required because only reference documentation and backup
  assets were added.

Unresolved:

- Active login/create-account UI still needs implementing in the real entry
  route; current `app.py` executes `dashboard.py` before the old login markup.
- The next step is to implement the split-screen auth page from
  `project_reference/DESIGN_AND_IMPLEMENTATION.md`, then test sign-up/sign-in
  against a working PostgreSQL environment.

### Design Documentation Session

Completed:

- Added `DESIGN_SPEC.md` with the exact implemented color palette, typography,
  spacing, dimensions, borders, shadows, route layouts, form constraints,
  responsive behavior, cache timing, data states, financial display rules,
  login recovery CSS, and known visual gaps.
- Linked the design specification from `README.md`.
- Preserved every current route and interaction state without changing runtime code.

QA:

- `py_compile` passed for `app.py`, `dashboard.py`, `database.py`, and
  `qa_browser_check.py`.
- Markdown links and handoff files were reviewed for correct relative paths.

Unresolved:

- The design specification describes multiple CSS systems across `app.py` and
  `dashboard.py`; consolidate them only after the login and route architecture
  are final.
- The next concrete step is to create a shared Streamlit theme/config and a
  single native-component style layer, while preserving the login recovery CSS.

### Implemented

- Added PostgreSQL-backed users, watchlists, snapshots, analysis history, actions, refresh runs, virtual transactions, and virtual positions.
- Added bcrypt password hashing and user-ID-scoped database helpers.
- Added virtual buy and virtual sell database operations.
- Added weighted cost basis updates for active virtual positions.
- Added realized P&L and allocated cost-basis columns to virtual sell records.
- Added other transaction charges to virtual buy and virtual sell UI calculations.
- Added Virtual Portfolio summary metrics:
  - total investment
  - current value
  - realized P&L
  - unrealized P&L
  - total P&L
  - return percentage
  - active and closed positions
- Added virtual performance-period controls and realized-P&L chart data.
- Added separate sidebar route state for Dashboard, My Portfolio, Virtual Portfolio, Stocks, ETFs, Mutual Funds, Market Intelligence, Watchlist, and Settings.
- Removed the temporary custom login gate added during implementation; the dashboard login flow is restored to the dashboard-only experience.
- Restored Groww access-token and holdings helper functions in `dashboard.py`.
- Restored and ran Python dependency installation.
- Added Playwright dependency and improved `qa_browser_check.py` so it does not require a password field.

### Verified

- `py_compile` passed for `app.py`, `dashboard.py`, `database.py`, and `qa_browser_check.py`.
- Streamlit app started successfully on `127.0.0.1:8503`.
- Playwright dashboard smoke test passed:
  - no page errors
  - no console errors
  - no body tracebacks
  - dashboard route rendered
  - Virtual Portfolio route rendered
- Temporary QA server was stopped after validation.

### Environment Blockers

- PostgreSQL was not fully testable because the local environment blocked the
  `psycopg` binary DLL through an Application Control policy.
- The app reports database unavailable at the active authentication gate; it
  does not assign a shared/local identity to bypass sign-in.
- Groww credentials were not confirmed in this session, so live Groww holdings should display unavailable status unless secrets are configured.

## Historical centered login design (inactive)

The previous password-only design is preserved below for provenance. It is not
the active login page. The current split-screen design is implemented in
`dashboard.py` and specified in `DESIGN_SPEC.md`.

The old page included:

- Sidebar, header, and toolbar hidden.
- Full-height centred login layout.
- Light blue radial background over `#f7fbff`.
- 520 px maximum login width.
- 24 px rounded white login card.
- 74 px rounded material-insights icon container.
- StockAgent title in navy `#102a43`.
- TradeLens subtitle.
- “Your Market. Your Intelligence. Your Edge.” caption.
- 20 px rounded form card.
- `Dashboard password` masked input.
- `Enter your password` placeholder.
- Blue gradient `Unlock dashboard` primary button.
- Incorrect-password error.

`app.py` remains a thin entry point that executes `dashboard.py`; do not
reactivate the old single-password gate.

## Remaining Work

1. Verify hosted PostgreSQL schema initialization and per-user isolation for
   imports, snapshots, reports, virtual positions, and actions; the local
   psycopg runtime remains blocked by Windows Application Control/libpq.
2. Privately configure the GitHub Actions database secret, AI secret, and
   account-name variable, then manually dispatch and inspect a scheduled-run
   outcome. Do not run with a shared Groww credential.
3. Decide whether user-derived risk profile, watchlist intent, or past decisions
   may be used for future personalization while preserving the approved AI data
   scope. Current reports do not use that behavioral history.
4. Evaluate recommendation targets against `price_history` after enough future
   prices have accumulated.
5. Add virtual-trading edge-case tests for partial/full sale, overselling, and
   per-user isolation; consider FIFO lot accounting for historical edge cases.
6. Replace static Dashboard market numbers with verified live data or clearly
   mark them unavailable/delayed.
7. Complete the sector-analysis placeholder and add route-level AppTest/browser
   coverage for all nine navigation routes.

## Handoff Rules for Future Sessions

- Read this file before editing.
- Preserve existing working functionality.
- Add a dated session entry before finishing.
- Update QA results after every test run.
- Move every temporary workaround into completed or blocked status.
- Never place the login design, route structure, or database behavior in chat only.
