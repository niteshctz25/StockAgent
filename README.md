# StockAgent

**Live site:** [https://stockagent-commandcentre.streamlit.app/](https://stockagent-commandcentre.streamlit.app/)
**Repository:** [niteshctz25/StockAgent](https://github.com/niteshctz25/StockAgent)

## Live market dashboard

- The authenticated shell uses a light sky-blue theme with subtle CSS motion
  graphics, floating frosted-glass cards, hover elevation, a pulsing live
  timestamp pill, an ambient hero banner, and a responsive global quote strip
  for NIFTY 50, SENSEX, and NIFTY BANK (supports desktop, mobile, and mobile
  **Desktop site** mode). Quotes come from Yahoo Finance, are cached for five
  minutes, and may be delayed; unavailable quotes are labeled instead of replaced
  with sample values.
- The sidebar contains Dashboard, My Portfolio, Virtual Portfolio, Market
  Intelligence, Watchlist, and Settings. Market Intelligence is separated into
  two independent tabs:
  - **Stocks:** **Top 10 Stocks** cards (SVG monogram logos, live INR market
    caps, target, stop-loss, upside %, RSI, hold days, confidence %, and a
    `View Details` 6-month candlestick dialog), **12 clickable Sector cards × 10
    stocks** (Energy & Power, PSU, Defence, Banking & Financial Services, IT &
    Technology, Infrastructure, Railway, Automobile & EV, Healthcare &
    Pharmaceuticals, FMCG, Metal & Mining, Renewable Energy — click any sector
    to view all 10 stocks and run 12-factor ranking, or expand the Top 5
    preview), bounded NSE stock/ETF screener, and live NSE sector index trends.
  - **Mutual Funds:** **26 curated Direct Plan Growth schemes** across **Equity**,
    **Debt**, and **Hybrid** categories with live MFAPI NAV history, risk badges,
    interactive NAV chart dialogs, `"Check AMC / Groww"` expense-ratio note, and
    full MFAPI scheme search.
- Virtual Portfolio includes a clean fresh-start empty state, a user-scoped
  **Clear virtual history** action (with confirmation), a **`Refresh prices`**
  button for uncached NSE/BSE Yahoo Finance quotes (with IST refresh timestamp
  and `Price source` column; no global cache clearing), and **Auto-analyze & buy
  at live market price** (paper trading only — enter symbol, exchange, and share
  count; StockAgent fetches the latest NSE/BSE price, runs multi-factor analysis,
  and records the simulated buy automatically without calling any brokerage API).
  Manual custom-price/date entry remains available in an expander.
- Dashboard portfolio totals come from the signed-in user's saved Groww
  statements, with quick-action buttons routing to My Portfolio, Virtual
  Portfolio, and Market Intelligence. Virtual paper-trading totals remain
  separate. The global search opens Market Intelligence and does not start a scan
  automatically.
- Watchlist supports user-scoped add/update/remove controls, batched live price
  lookups, and IST timestamps. Settings persists full name and risk profile to
  PostgreSQL.
- Uses 5-minute NSE/BSE candles (5-day window for off-hours availability, daily
  fallback) for the latest available Yahoo Finance price.
- Caches current-price data for 2 minutes and technical analysis for 5 minutes;
  data refreshes on user-initiated refresh buttons or scheduled runs, not on a
  background UI timer.
- Stock and ETF searches match against the NSE equity universe before the
  scanner applies its selected limit. Scans are explicit, capped at 200
  symbols, and their displayed results persist until another scan is started.
- The 1-minute or 5-minute feed depends on Yahoo Finance availability and may be delayed.
- Buy/sell/hold labels are technical indicators, not confirmed investment advice or guaranteed targets.

## Run locally

1. Install the dependencies:

       py -3 -m pip install -r requirements.txt

2. Set `DATABASE_URL` in a local `.env` file or `.streamlit\secrets.toml`.
   Optionally set `GEMINI_API_KEY` for AI reports. Never commit either value.
3. Start the app:

       py -3 -m streamlit run app.py

Create a user from the sign-in page. Authentication and user data require a
reachable PostgreSQL database; the app does not grant access through a shared
dashboard password when PostgreSQL is unavailable.

## Source layout

- `app.py` is the Streamlit launch entry point.
- `dashboard.py` loads configuration, enforces the auth gate, and dispatches
  the selected route.
- `ui/` contains the focused auth, layout, cached data, dashboard, portfolio,
  market-intelligence, and virtual-portfolio modules.
- Shared database, market-analysis, portfolio-data, and refresh modules remain
  at the root for the app and scheduled GitHub Actions runner.
- `tests/` contains the automated regression and AppTest checks.

## Persistence and data flow

The app initializes `schema.sql` at startup, authenticates users with bcrypt
(with server-side sliding-window rate limiting and timing-safe checks), keeps
users signed in across refreshes via opaque SHA-256-hashed PostgreSQL sessions
(`user_sessions` + `SameSite=Lax` cookie, `Secure` on HTTPS), and scopes
user-owned database operations by the authenticated UUID. The top-right account
dropdown provides **My Profile**, **Settings**, and **Logout** (with
confirmation and server-side revocation). Upload Groww stock and mutual-fund
statements (up to 10 MB, validated against zip bombs) in My Portfolio; saved
imports remain separate per user and per asset type. Current P&L is calculated
locally from the uploaded quantities and cost basis, with available Yahoo
Finance prices and MFAPI NAVs refreshed on manual request or the scheduled
weekday runs. AI reports include 1M/2M/3M/6M/1Y estimates and up to 10 non-held
NSE research candidates. They use instrument names/symbols and public market
indicators, not holdings quantities, cost basis, total portfolio values, or P&L.
Virtual trading remains strictly persisted in PostgreSQL (fails closed if DB is
unavailable), separate from real Groww holdings, and never submits broker
orders or deletes historical trades during startup migrations. Weekday reports
are scheduled for 8:30 AM IST and 9:30 AM IST through GitHub Actions; scheduled
execution may be delayed by GitHub. See
[the architecture and implementation flow](project_reference/DESIGN_AND_IMPLEMENTATION.md)
for limitations, QA status, and remaining hosted-database checks.

### Configure scheduled refresh

In the GitHub repository, open **Settings > Secrets and variables > Actions**:

- Add `DATABASE_URL` as a repository secret using the same PostgreSQL connection
  URL as the app's Streamlit secret.
- Add `STOCKAGENT_USERNAME` as a repository variable. It must match the account
  that uploaded the Groww statement(s) to refresh.
- Add `GEMINI_API_KEY` as a repository secret only if scheduled AI screening
  is wanted; the price/NAV refresh can run without it.

Do not paste these values into issues, chat, or commits. The workflow validates
the required database and username settings before installing dependencies.

## Recommended live hosting

Live app: [https://stockagent-commandcentre.streamlit.app/](https://stockagent-commandcentre.streamlit.app/).
Source repository: [niteshctz25/StockAgent](https://github.com/niteshctz25/StockAgent).

Use GitHub as the source repository, Streamlit Community Cloud to run the
Streamlit app, and a managed PostgreSQL provider such as Neon for the database.
The app uses standard PostgreSQL connections, so the database provider can be
changed without application-specific hosting code.

1. Deploy `app.py` from the GitHub repository in Streamlit Community Cloud.
2. Create a PostgreSQL database and set `DATABASE_URL` in the app's Secrets
   settings. Include the provider-required TLS options in that secret.
3. Add `GEMINI_API_KEY` to the host's Secrets settings only when AI reports
   are enabled. The app does not accept Groww API credentials; upload statements
   from the signed-in account instead.
4. Confirm the schema is initialized and test sign-up/sign-in before sharing
   the deployed URL.

Vercel is not recommended for this Streamlit application: its native runtime
expects a long-running Streamlit server and WebSocket connections. Hosting on
Vercel would require a separate frontend/API architecture. GitHub Pages also
cannot run this Python application. This hosting path is a recommendation, not
a completed or database-verified deployment.

## Privacy
Never commit your holdings file or secrets. The AI button sends stock symbols and
indicators to Google, not your quantities or amounts.

The app is configured for public account sign-up. Live Groww API sync is
disabled; portfolio statements are saved under the signed-in user's account.
The optional Gemini key is server-side. AI requests contain instrument names,
symbols, and public indicators, but exclude holding quantities and financial
amounts.

## Implementation handoff

See [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) for completed changes,
verification results, login-design recovery details, known blockers, and the
exact remaining implementation plan.

Automated regression and AppTest checks are grouped under `tests/`. Run the
unit and dashboard checks from the repository root with:

       py -3 -m unittest tests.qa_market_check tests.qa_dashboard_check tests.qa_database_check tests.qa_portfolio_check

See [DESIGN_SPEC.md](DESIGN_SPEC.md) for exact colors, dimensions, typography,
spacing, component states, route layouts, responsive rules, and login recovery
details.

## Project status and next steps

The up-to-date list of completed work, verified QA, blockers, and next
implementation steps is maintained in
[IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).

## Project portfolio summary

### TradeLens – Agentic AI Algorithmic Trading Platform

- **Multi-agent architecture:** Designed a five-agent workflow: Buy Sniper, Trading Guard, News Advisor, Forensic Analyst, and Gold Bot for NSE equity analysis.
- **Hybrid decision engine:** Combined 15 technical and fundamental indicators—including MACD, CMF, Bollinger Squeeze, RSI, and ADX—with Gemini/Groq news sentiment in a 42-point scoring model using regime-aware capital allocation and distribution vetoes.
- **Quantitative risk controls:** Implemented three-tier Chandelier ATR trailing stops anchored to peak prices, dynamic targets of at least 1.8x ATR, and stop-loss rules targeting a minimum risk-reward ratio of 1.2:1.
- **Automation and monitoring:** Built a React/TypeScript terminal backed by FastAPI for equity-curve visualization and recurring workflows through seven GitHub Actions workflows and Cloudflare Workers.
