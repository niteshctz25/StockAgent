# StockAgent

## Live market dashboard

- Uses 5-minute NSE candles for the latest available market price.
- Refreshes live prices every 60 seconds and technical analysis every 5 minutes.
- Stock and ETF searches match against the NSE symbol universe before the
  scanner applies its result limit; Market Intelligence analyzes matching
  symbols when a search query is supplied.
- The 1-minute or 5-minute feed depends on Yahoo Finance availability and may be delayed.
- Buy/sell/hold labels are technical indicators, not confirmed investment advice or guaranteed targets.

## Run locally

1. Install the dependencies:

       py -3 -m pip install -r requirements.txt

2. Set `DATABASE_URL` in a local `.env` file or `.streamlit\secrets.toml`.
   Add `GEMINI_API_KEY` and Groww secrets only when those integrations are used.
   Never commit these values.
3. Start the app:

       py -3 -m streamlit run app.py

Create a user from the sign-in page. Authentication and user data require a
reachable PostgreSQL database; the app does not grant access through a shared
dashboard password when PostgreSQL is unavailable.

## Persistence and data flow

The app initializes `schema.sql` at startup, authenticates users with bcrypt,
and scopes user-owned database operations by the authenticated UUID. Groww sync
and uploaded exports save portfolio snapshots; watchlist changes and virtual
trades persist their corresponding user actions transactionally. Virtual
trading is separate from real Groww holdings and never submits broker orders.
The current personalized 3M/6M/1Y recommendation flow is not yet wired to the
stored user context. See
[the architecture and implementation flow](project_reference/DESIGN_AND_IMPLEMENTATION.md)
for the full request paths, QA status, and remaining hosted-database checks.

## Recommended live hosting

Source repository: [niteshctz25/StockAgent](https://github.com/niteshctz25/StockAgent).

Use GitHub as the source repository, Streamlit Community Cloud to run the
Streamlit app, and a managed PostgreSQL provider such as Neon for the database.
The app uses standard PostgreSQL connections, so the database provider can be
changed without application-specific hosting code.

1. Deploy `app.py` from the GitHub repository in Streamlit Community Cloud.
2. Create a PostgreSQL database and set `DATABASE_URL` in the app's Secrets
   settings. Include the provider-required TLS options in that secret.
3. Add optional AI and Groww credentials to the host's Secrets settings only
   when those features are enabled.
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

The app is configured for public account sign-up. Groww credentials in
Streamlit Secrets are application-wide, not per-user; do not configure Groww
credentials for the public app until live sync is restricted to an approved
owner account.

## Implementation handoff

See [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) for completed changes,
verification results, login-design recovery details, known blockers, and the
exact remaining implementation plan.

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
