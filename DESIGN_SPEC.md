# StockAgent Complete Design Specification

Last updated: 2026-12-25

This document records the visual design and component specification as implemented.
It is a recovery and maintenance reference. Update it whenever a color, font,
size, spacing, border, route layout, state, or interaction changes.

Current redesign note (2026-12-25): the top-right account area inside
`floating-topbar` is now a pill-styled **`st.popover`** dropdown menu (white
surface, `#DBE4F0` border, `999px` radius, sky-blue hover glow, closes on
outside click, responsive across `1440px`, `980px` mobile Desktop-site, and
`390px`) displaying the avatar/username header, **My Profile** (account info
`@st.dialog` with role, risk profile, and IST timestamps), **Settings** (routes
to Settings), and **Logout** (`@st.dialog("Confirm logout")` with `Cancel`,
`Yes, log out`, and `Log out from all devices`).

Prior redesign note (2026-12-21): the authenticated shell removes the
redundant horizontal floating dock, keeps the sky-blue palette with subtle
animated gradient background and drifting SVG financial motifs
(`prefers-reduced-motion` safe), fixes right-edge clipping via intrinsic
`repeat(auto-fit, minmax(...))` grids, and adds mobile **Desktop site** mode
(`<=1100px` / `980px`) and coarse-pointer touch ergonomics. Market Intelligence
is split into two independent top-level tab cards: **Stocks** (active deep navy
gradient `#0B1F3A → #153560 → #0284C7`, inactive crisp white) with Top 10
cards (SVG monogram avatars, market cap, KPIs, `View Details →` dialog) and a
2-column grid of 12 clickable Sector cards (10 verified NSE stocks each, real
`Explore & Analyze Top 10 →` buttons opening an inline Sector Hero detail view
with `← All 12 Sectors`, jump dropdown, 12-factor Top 10 analysis, and Top 5
quick preview); and **Mutual Funds** with Equity/Debt/Hybrid filter cards, risk
badges, and honest `"Check AMC / Groww"` expense ratio labeling. Virtual
Portfolio displays a dashed sky-blue empty state card (`Start Fresh — No Virtual
Trades Yet`) when empty. Framer Motion is not used because the stack stays on
Streamlit/Python/PostgreSQL.

## 1. Design direction

StockAgent is a Groww-inspired Indian market intelligence dashboard.

- Visual character: clean, professional, premium, data-first.
- Page background: very light cool grey.
- Primary surfaces: white cards and panels.
- Primary accent: bright blue.
- Positive values: green.
- Negative values: red.
- Text: navy for primary text and slate for secondary text.
- Borders: very light blue-grey.
- Corners: mostly 12 px to 18 px; not aggressively pill-shaped.
- Shadows: subtle and low contrast.
- Charts and tables: native Streamlit elements plus light container borders.
- No decorative oversized artwork in the authenticated dashboard.
- Market and financial values use Indian rupee formatting with commas.

## 2. Fonts

- Streamlit theme font: `sans-serif`.
- Streamlit-native font fallback is used where a CSS element is not styled.
- Default dashboard title/banner: 36 px, navy, weight 800.
- StockAgent sidebar title: 23 px, weight 800.
- Command title: 29 px, letter spacing `-0.6px`.
- Command mobile title: 22 px.
- User name: 14 px, weight 600.
- Form and button text: 14 px or 15 px depending on the native Streamlit control.
- KPI label: 12 px.
- KPI value: 20 px, weight 800.
- Status and badge text: 12 px.
- Body/subtitle text: 13 px to 15 px.
- Caption and disclaimer: approximately 12 px to 13 px.
- Sidebar helper text: 11 px.
- Form labels use a 650 weight in the login design.
- Button login text: 700 weight.

## 3. Complete color palette

### Core

| Use | Hex | RGB |
|---|---|---|
| Main cool-grey background | `#F8FBFF` | 248, 251, 255 |
| Sidebar/login background | `#F4F9FF` | 244, 249, 255 |
| Alternate login/background | `#F0F7FF` | 240, 247, 255 |
| White surfaces | `#FFFFFF` | 255, 255, 255 |
| Primary navy text | `#0F172A` | 15, 23, 42 |
| Primary sky blue | `#0284C7` | 2, 132, 199 |
| Secondary blue | `#2563EB` | 37, 99, 235 |
| Light blue surface | `#E0F2FE` | 224, 242, 254 |
| Alternate deep navy | `#102A43` | 16, 42, 67 |
| Original app text navy | `#172033` | 23, 32, 51 |
| Primary blue | `#0284C7` or `#2563EB` | 2, 132, 199 / 37, 99, 235 |
| Dashboard sky blue | `#0284C7` | 2, 132, 199 |
| Secondary blue | `#2563EB` | 37, 99, 235 |
| Light blue surface | `#E0F2FE` | 224, 242, 254 |
| Search/banner pale blue | `#E8F1FD` | 232, 241, 253 |
| Search/banner middle blue | `#D3E4FC` | 211, 228, 252 |
| Search/banner end blue | `#BDD7FB` | 189, 215, 251 |

### Borders and neutrals

| Use | Hex | RGB |
|---|---|---|
| Dashboard border | `#DBEAFE` | 219, 234, 254 |
| Original app border | `#E7EBF2` | 231, 235, 242 |
| Search/input border | `#DCE4F0` | 220, 228, 240 |
| Login border | `#DBEAFF` | 219, 234, 255 |
| Login input border | `#CBDCF0` | 203, 220, 240 |
| Secondary slate | `#64748B` | 100, 116, 139 |
| Muted grey | `#667085` | 102, 112, 133 |
| Login secondary text | `#718096` | 113, 128, 150 |

### Semantics

| Use | Hex | RGB |
|---|---|---|
| Positive green | `#16A34A` | 22, 163, 74 |
| Alternate app green | `#14946E` | 20, 148, 110 |
| Live badge background | `#DCFCE7` | 220, 252, 231 |
| Live badge text | `#15803D` | 21, 128, 61 |
| Sync banner background | `#EAF7EE` | 234, 247, 238 |
| Sync banner border | `#CBEAD5` | 203, 234, 213 |
| Negative/red | `#D9485F` | 217, 72, 95 |
| Sell badge background | `#FEE2E2` | 254, 226, 226 |
| Sell badge text | `#B91C1C` | 185, 28, 28 |
| Hold badge background | `#DBEAFE` | 219, 234, 254 |
| Hold badge text | `#1D4ED8` | 29, 78, 216 |
| Buy badge background | `#DCFCE7` | 220, 252, 231 |
| Buy badge text | `#15803D` | 21, 128, 61 |

## 4. Global dashboard geometry

### Main page

- Main block max width: 1450 px.
- Main block top padding: 4.2 rem.
- Main block bottom padding: 2 rem.
- Main block left padding: 2.5 rem.
- Main block right padding: 2.5 rem.
- Default mobile block padding: 12 px top, 10 px horizontal, 80 px bottom.
- Header height: 3.5 rem.
- Header background: transparent.
- Main app background: `#F8FBFF`.

### Sidebar

- Background: `#F4F9FF`.
- Right border: 1 px solid `#DBEAFE`.
- Width: native Streamlit sidebar width on desktop.
- Mobile width: 18 rem.
- Sidebar brand title: 23 px.
- Sidebar brand subtitle: 11 px.
- Sidebar content uses full-width primary or secondary buttons.
- Sidebar is navigation, AI assistant, My Portfolio refresh guidance, and
  sign-out area. It has no periodic refresh control.

### Search and profile row

- Layout widths: 2.8 / 0.8 / 1.6 columns.
- Search input height: native 52-ish Streamlit input with 24 px rounded corners.
- Search input border: 1 px `#DCE4F0`.
- Search input background: white.
- Search input horizontal padding: 18 px.
- Search input vertical padding: 10 px.
- Search input text: 14 px.
- Search input text color: `#0F172A`.
- Search input shadow: `0 2px 6px rgba(15,23,42,.04)`.
- Profile row height: 42 px.
- Profile row gap: 12 px.
- Avatar: 36 px square, 50% radius.
- Avatar minimum width: 36 px.
- Avatar background: `#0B63E5`.
- Avatar text: white, 13 px, weight 700.
- Avatar shadow: `0 2px 6px rgba(11,99,229,.25)`.

## 5. Header and market quote strip

- The authenticated header includes global search, user initials, StockAgent
  title/tagline, and IST clock.
- Global search routes to Market Intelligence and prefills its search field;
  it does not run analysis until the user clicks a scan button.
- Hero border: 1 px `#DBEAFE`.
- Border radius: 18 px.
- Padding: 22 px 26 px.
- Background: `linear-gradient(120deg,#E0F2FE,#F0F9FF)`.
- Title: 30 px, navy `#0F172A`; brand accent `#0284C7`.
- Subtitle: 14 px, slate `#475569`, weight 600.
- Status pill shows the current IST time and explicitly says quotes may be
  delayed.
- Three quote cards show NIFTY 50, SENSEX, and NIFTY BANK values and daily
  percentage changes when available. They use Yahoo Finance daily data, cached
  for five minutes, and display the quote date/source. Missing quotes show
  “Unavailable”; no fixed sample prices or inferred market-open state are used.
- Quote strip: three equal desktop columns, white cards, 14 px corners, and
  `#DBEAFE` borders; one column per row on narrow screens.

## 6. Card and metric rules

- Metric/card background: white.
- Metric/card border: 1 px `#DDE7EF`.
- Metric/card border radius: 14 px.
- Metric/card shadow: `0 5px 18px rgba(27,63,88,.04)`.
- Metric label: `#667085`.
- Metric value: `#102A43`.
- Metric padding: 18 px 20 px in the original theme.
- Dashboard metric border is enabled with `border=True`.
- Virtual and real portfolio summary uses 4-column rows on desktop.
- Mobile columns collapse to 100% width.
- KPI custom strip: CSS grid, 3 equal columns, 14 px gap.
- KPI pill background: `#F8FAFC`.
- KPI pill border: 1 px `#E2E8F0`.
- KPI pill radius: 12 px.
- KPI pill padding: 12 px 16 px.
- KPI label: 12 px, `#64748B`.
- KPI value: 20 px, `#0F172A`, weight 800.
- Positive KPI value: green `#16A34A`.

## 7. Sidebar navigation

Navigation order:

1. Dashboard
2. My Portfolio
3. Virtual Portfolio
4. Market Intelligence
5. Watchlist
6. Settings

### Navigation states

- Active button: Streamlit primary type.
- Inactive button: Streamlit secondary type.
- Button content includes an emoji icon and label.
- Active route is stored in `st.session_state.active_nav`.
- Clicking a route changes state and reruns the app.
- Database status is rendered as a sidebar caption.
- Full-width sign-out and portfolio-analysis navigation buttons use native
  Streamlit sizing.

### AI assistant card

- Margin top: 16 px.
- Text alignment: center.
- Border: 1 px `#DCE7F9`.
- Border radius: 16 px.
- Padding: 14 px.
- Background: `#EEF4FF`.
- Icon size: 32 px.
- Title: 700 weight, `#0F172A`.
- Description: 11 px, `#64748B`; describes portfolio research and saved
  reports.
- Button navigates to My Portfolio. It does not display a fabricated AI
  response.

## 8. Dashboard route

### Portfolio overview

- Four metrics use the signed-in user's saved Groww imports: invested,
  statement/saved portfolio value, unrealized P&L, and holding count.
- A caption notes that values use the latest saved import or refresh and may
  be stale.
- A separate virtual summary shows virtual invested cost basis, active
  virtual positions, and “Paper trading only.”
- Real Groww holdings and virtual positions are never combined. Missing data
  uses a clear empty/unavailable state, not sample values.
- Market indices are displayed in the global quote strip (section 5), not as
  hardcoded dashboard metrics.

## 9. My Portfolio route

- Route title: “Saved Groww statements”.
- A multi-file CSV/XLSX uploader accepts one stock statement and one
  mutual-fund statement in a single import action.
- “Import or replace selected statements” is explicit; re-importing the same
  file is idempotent and duplicate asset types are rejected.
- Three summary metrics display Invested, Current value, and Unrealized P&L
  with percentage delta.
- Holdings are separated into All holdings, Stocks, ETFs, and Mutual funds
  internal tabs.
- ETF classification is a conservative name/symbol heuristic for ETF/BEES;
  unmatched funds may remain in Stocks. Persisted Groww asset types are not
  modified by the display heuristic.
- Stock and mutual-fund holdings are rendered in separate tables with name,
  symbol/unmapped state, units, average cost, current price/NAV, invested,
  current value, P&L, return, and quote freshness.
- Statement source date, save time, and latest market-refresh time are shown;
  timestamps are formatted as IST.
- Manual analysis mode offers pre-market or intraday plus 1M/2M/3M/6M/1Y
  estimates. The action refreshes market data and requests a report; it is not
  run automatically on page load or file upload.
- The latest report shows held vs. new-candidate status, recommendation,
  confidence, intraday action, target horizons, and expandable rationale.
- Use muted status/disclaimer copy to explain delayed external quotes, estimate
  uncertainty, and that candidates are research shortlists rather than buy
  instructions. No brokerage orders are submitted.

## 10. Virtual Portfolio route

### Summary row 1

- 4 equal columns.
- Virtual investment.
- Current value.
- Realized P&L.
- Unrealized P&L.

### Summary row 2

- 4 equal columns.
- Total P&L with percentage delta.
- Active positions.
- Closed positions.
- Total transactions.

### Performance control

- Segmented control options:
  - 1 Week
  - 1 Month
  - 3 Months
  - 6 Months
  - 1 Year
  - All Time
- Default: All Time.
- Chart height: 220 px.
- Chart shows cumulative realized P&L for sell transactions.

### Tabs

- Buy
- Sell
- Holdings
- Transaction history

## 11. Virtual Buy form

- Entire form is native Streamlit form.
- Primary submit button: full width.
- Two-column first field row.
- Stock symbol text input:
  - placeholder: `RELIANCE`
  - normalized uppercase.
- Exchange: segmented control with `NSE`, `BSE`.
- Default exchange: NSE.
- Purchase date: native date input.
- Default date: current IST date.
- Purchase price:
  - minimum: `0.01`
  - default: `100.0`
  - step: `1.0`
- Quantity:
  - minimum: `0.0001`
  - default: `1.0`
  - step: `1.0`
- Brokerage/charges:
  - minimum: `0`
  - default: `0`
  - step: `10`
- Other transaction charges:
  - minimum: `0`
  - default: `0`
  - step: `10`
- Investment notes: text area.
- Submit label: “Confirm Virtual Purchase”.
- Success text includes quantity, symbol, and full buy cost.
- Invalid symbol shows inline error.

## 12. Virtual Sell form

- Active holding select list format:
  `{symbol} · {remaining quantity} shares · {exchange}`
- Selling date: native date input.
- Selling price:
  - minimum: `0.01`
  - default: `100.0`
  - step: `1.0`
- Quantity to sell:
  - minimum: `0.0001`
  - maximum: remaining virtual quantity
  - default: remaining quantity
  - step: `1.0`
- Selling charges:
  - minimum: `0`
  - default: `0`
  - step: `10`
- Other selling charges:
  - minimum: `0`
  - default: `0`
  - step: `10`
- Sell notes: text input.
- Submit label: “Confirm Virtual Sell”.
- Overselling must be blocked by database and widget constraints.

## 13. Virtual Holdings table

Columns:

- Symbol
- Quantity
- Average purchase price
- Current market price
- Invested cost
- Current value
- Unrealized P&L
- Return percentage
- Exchange

Behavior:

- Current price comes from the existing live-price cache.
- If price is unavailable, average cost is used as a neutral fallback.
- Return percentage is unrealized P&L divided by cost basis.
- Table uses the native bordered dataframe style.

## 14. Transaction history

Transaction table displays database or session-state records according to persistence availability.

Fields:

- ID
- stock symbol
- stock name
- exchange
- transaction type
- transaction date
- quantity
- price
- brokerage
- other charges
- notes
- allocated cost basis
- realized P&L
- created timestamp

## 15. Stock research within Market Intelligence

Stock research is not a top-level sidebar route; it remains available through
the Market Intelligence page.

- Title: “NSE stock screener”.
- Symbol search.
- Universe scan size options:
  - 50
  - 100
  - 200
  - default: 100
- Primary scan button starts analysis explicitly; results persist in the
  session until the user starts another scan.
- Ranked table columns:
  - symbol
  - price
  - today percentage
  - month percentage
  - RSI
  - volatility percentage
  - score
  - target
  - stop-loss
  - action
- Watchlist action saves the symbol as `STOCK`.
- Candlestick chart uses a six-month NSE history.
- Chart type: candlestick.

## 16. ETF research within Market Intelligence

- The NSE ETF screener remains accessible under Market Intelligence.
- Symbol search.
- Universe scan size options: 50, 100, or 200; default: 100.
- Scan button starts analysis explicitly; results persist in the session.
- ETF universe is currently a short fallback universe.
- Ranked table columns match the stock screener.
- Watchlist action saves the symbol as `ETF`.
- Candlestick chart uses a six-month NSE history.
- Current page relies on symbol heuristics, not a separate ETF API.

## 17. Mutual funds

- Saved mutual-fund holdings are shown in the My Portfolio internal tab.
- Market Intelligence continues to expose public fund performance and NAV
  charts.
- Fund values are refreshed from the latest available MFAPI NAV; no intraday
  mutual-fund signals are shown.
- Live Groww API sync and app-wide Groww credentials are disabled.

## 18. Market Intelligence route

- Title: “Market insights and trends”.
- Four expandable sections:
  - Top 10 AI-ranked stocks & mutual funds (expanded by default; tabs for Top 10
    Stocks and Top 10 Mutual Funds with explicit scan buttons, tables, floating
    pick cards, targets, stop-loss/review levels, upside %, hold periods,
    confidence %, and rationale; optional Gemini rationale enrichment when
    `GEMINI_API_KEY` is set)
  - NSE stock and ETF screener (enhanced with confidence %, target, stop-loss,
    upside %, hold days, signal, and rationale)
  - Mutual fund performance (MFAPI search & NAV history)
  - Sector and market trends (collapsed by default; explicit button loads 10
    live NSE sector indices from Yahoo Finance with 1D/1M/3M %, trend badge,
    and 1M bar chart)
- NSE screener scan size is 50, 100, or 200 symbols (default: 50); the
  separate results limit controls only how many ranked rows are displayed.
- All scans run only after the user clicks their button; results are retained in
  session state rather than recomputed on every app rerun.
- Mutual-fund section searches the real MFAPI scheme catalogue (`code`, `name`)
  and displays up to 50 matching schemes. Selecting a fund and clicking "Show
  NAV history" displays latest NAV, as-of date, computed 1M/3M/6M/1Y returns
  (when sufficient history exists), and a 300 px NAV chart (`width="stretch"`).
- Charts and risk values must remain labeled as informational.

## 19. Watchlist route

- Title: “My watchlist”.
- Expandable “Add or update watchlist symbol” form backed by
  `database.add_watchlist_item` (symbol, asset type, optional target buy price,
  optional notes).
- Table fields:
  - symbol
  - asset type
  - current price (batched Yahoo Finance lookup)
  - target buy price
  - notes
  - added timestamp formatted in IST
- Remove control backed by `database.remove_watchlist_item` scoped by `user_id`.
- Missing database configuration shows a persistence warning.

## 20. Settings route

- Title: Settings.
- Two-column profile form backed by `database.update_user_profile`:
  - Full name
  - Risk profile
- Risk profile options:
  - CONSERVATIVE
  - MODERATE
  - AGGRESSIVE
- Default: MODERATE (loaded from `users.risk_profile`).
- Save button validates and persists changes to PostgreSQL and updates the
  active session display name and risk profile.
- Database status is disabled/read-only.
- Copy states that portfolio statements are user-scoped and AI keys belong in
  private app secrets; Groww API credentials are not accepted by the current app.

## 21. Active split-screen authentication

The source of truth is `project_reference/assets/LoginPage.png`. The active
implementation is `render_authentication` in `ui/auth.py`; `app.py` runs
`dashboard.py`, which gates unauthenticated sessions into `ui/auth.py`. Desktop
and mobile screenshots were verified in Chromium.

### Full-screen geometry

- Sidebar, Streamlit header, toolbar, and footer: hidden on the auth route.
- Main content max width and padding: none.
- Root vertical gap before the two columns: 0 px.
- Two equal-width columns, `gap=None`; desktop panel split: 50% / 50%.
- Both panel minimum heights: `100vh`.
- Login background: light airy sky-blue gradient with subtle ambient glow orb
  (disabled under `prefers-reduced-motion`).
- Narrow screens: Streamlit columns stack at its 640 px wrapping breakpoint.
- Auth CSS adjusts panel spacing under 850 px; left story min-height becomes
  480 px and right panel uses natural content height.

### Left brand panel

- Panel background:
  `radial-gradient(ellipse at 75% 30%, rgba(14,165,233,.12), transparent 42%)`
  over `linear-gradient(135deg, #E0F2FE 0%, #F0F9FF 100%)`.
- Panel padding reserves bottom clearance (`clamp(185px, 27vh, 250px)`) so the
  bottom illustration does not overlap feature items on shorter desktop heights.
- Overflow: hidden; isolated stacking context.
- Brand row: 24 px, weight 750, letter spacing `-0.4px`, 12 px gap.
- Logo tile: 44 × 44 px, 13 px radius, 1 px translucent cyan border,
  gradient `#0EA5E9` → `#2563EB`, white `#FFFFFF` bar icon, blue glow.
- Headline block top margin: `clamp(24px, 5vh, 64px)`.
- Headline: `clamp(34px, 4vw, 52px)`, line-height 1.08, letter spacing
  `-1.4px`, `#0F172A`, bottom margin 18 px.
- Subtitle: max width 560 px, 17 px, line-height 1.7, `#475569`.
- Feature list: 15 px, weight 550, `#0F172A`; top margin 32 px; 17 px between
  rows; 24 px sky-blue `#0284C7` line icons.
- Illustration: `static/login-illustration.svg`, transparent cyan analyst,
  candlesticks and rising trendline; width 100%, height 30%, anchored bottom,
  `object-fit: contain`, opacity .82, multiply blend mode.

### Right sign-in and create-account panel

- Panel: white (`rgba(255,255,255,.94)`), minimum height 100 vh, vertically centered.
- Desktop padding: `28px clamp(24px, 6vw, 110px)`.
- Mobile horizontal padding: 28 px; top 38 px, bottom 48 px.
- Brand row: 22 px, weight 750, 12 px gap; bottom margin 24 px.
- Logo tile: 40 × 40 px, 13 px radius, white icon, same gradient and blue glow.
- Heading: “Welcome back”; 32 px, weight 750, color `#0F172A`, letter spacing
  `-0.7px`.
- Supporting copy: 15 px, `#475569`, 20 px bottom margin.
- Switcher: native Streamlit tabs, equal-width 42 px controls; 5 px gap and
  padding; `#EFF6FF` track, 12 px radius. Selected item is white with a subtle
  shadow and blue `#2563EB` text; the default underline is hidden.
- Forms: native Streamlit forms, no outer border; 18 px top padding.
- Field labels: 13 px, weight 650, `#243B53`.
- Inputs: minimum 46 px, white, 1 px `#BFDBFE` border, 10 px radius. Focus
  border `#0284C7` with `0 0 0 3px rgba(14,165,233,.14)` ring.
- Password inputs retain Streamlit's native visibility toggle; Create Account
  password shows a help tooltip stating the 12-character minimum (max 72 bytes).
- Primary action: minimum 48 px, full width, 10 px radius, white 700-weight
  text, `#2563EB` background, `#1D4ED8` hover lift, soft blue shadow.
- Disabled action: muted `#CBD5E1` background with `#475569` text, no shadow,
  `cursor: not-allowed`.
- Footer: centered uppercase telemetry caption; 10 px, 700 weight,
  `#475569`, `.8px` letter spacing, 30 px top margin. One line on desktop and
  allowed to wrap on mobile.
- Database-unavailable state: visible red error alert; sign-in and account
  creation submit buttons are disabled. The gate does not assign a local or
  shared identity.
- No social sign-in, Google button, or remember-me checkbox.

### Mobile behavior

- At widths up to 850 px, left/right panels no longer require a 100 vh minimum.
- Left story: 480 px minimum height, padding `34px 28px 150px`; headline 36 px,
  subtitle 15 px, art container height 30%.
- Main columns stack at the native 640 px breakpoint; form remains full-width
  within 28 px side padding.
- Footer may wrap; browser QA confirms no horizontal overflow at 390 px.

### Color contrast note

The active left-panel headline uses `#0F172A` on pale sky-blue, logo bars use
`#FFFFFF` on `#0EA5E9` → `#2563EB`, active submit buttons use `#FFFFFF` on
`#2563EB`, and disabled submit buttons use `#475569` on `#CBD5E1`.

### Floating interactive shell

- Top command bar (`.st-key-floating-topbar`): frosted white glass card with
  search input and profile badge (no dropdown chevron).
- Hero banner: layered radial sky-blue glow, floating orb aura, and pulsing
  cyan status dot beside the IST timestamp pill.
- Index quote cards: elevated floating cards with 3 px top accent strips
  (`#16A34A` positive, `#DC2626` negative, `#0284C7` neutral) and hover lift.
- Floating quick-action dock (`.st-key-floating-dock`): sticky frosted-glass
  pill centered above page content with Material icons (`Home`, `Portfolio`,
  `Virtual`, `Markets`, `Watch`), adapting to full width on mobile (`<= 700 px`).
- Metric cards, expanders, tabs, and dataframes inherit soft sky-blue floating
  elevation and hover transitions. All animations and transitions respect
  `prefers-reduced-motion: reduce`.

### Historical centered login (inactive)

The earlier password-only page after the entry-point code in `app.py` is kept
only as design history: pale `#F7FBFF` radial background, 520 px maximum card,
24 px rounded white card, 74 px icon tile, `#102A43` StockAgent heading, 52 px
password input and gradient “Unlock dashboard” button. This is not the active
multi-user login and must not be re-enabled as a shared-password gate.

## 22. Responsive behavior

- Desktop layout: 1450 px maximum main block.
- Desktop KPI rows: 3 or 4 columns depending on route.
- Streamlit columns become full-width below 700 px.
- Mobile block horizontal padding: 10 px.
- Mobile block bottom padding: 80 px.
- Mobile sidebar width: 18 rem.
- Mobile command title: 22 px.
- Mobile metrics: 12 px 14 px padding.
- Mobile metric values: 22 px.
- Mobile tabs: 8 px 10 px padding and 13 px text.
- Global market strip stacks its quote cards in one column on narrow screens.
- Tab list allows horizontal overflow.

## 23. Interaction states

### Data states

- Loading: native Streamlit spinner or cached-data spinner.
- Success: green success alert.
- Error: red Streamlit error alert.
- Warning: amber warning alert.

- Informational: blue or muted info alert.
- No data: route-specific information message.
- API unavailable: warning or info message and fallback upload where available.
- Virtual dashboard summary query failure: show an amber warning and render
  “Unavailable” for all virtual summary metrics.
- Virtual Portfolio route load failure: show a red error alert and stop rendering
  that route rather than showing empty holdings/history as if no data existed.
- Watchlist load failure: log the exception and show a generic warning.
- Portfolio import failure: display the selected file index and parser/database
  error without showing or logging its potentially sensitive filename.
- Market/NAV refresh limitation: retain the last uploaded or refreshed quote,
  mark its status as stale, and show a partial-refresh warning.
- Gemini failure: keep the successfully refreshed prices and snapshot, mark the
  run partial, and show that the AI report is unavailable.
- Database persistence failure: show an error instead of presenting a saved
  import or report as successful.

### Data freshness

- Current-price data cache: 1 hour.
- Market analysis cache: 5 minutes.
- NSE universe cache: 24 hours.
- ETF universe cache: 24 hours.
- Mutual-fund list cache: 24 hours.
- Mutual-fund NAV cache: 1 hour.
- Candles cache: 5 minutes.

### Position states

- Active: remaining quantity greater than zero.
- Closed: position removed after full sale.
- Partial sale: remaining quantity and cost basis are reduced proportionally.
- Oversell: database rejects quantity above remaining quantity.
- No position: sell and holdings tabs explain that no active position exists.

## 24. Financial display rules

- Currency: Indian rupee symbol `₹`.
- Summary values use no decimal places with thousands separators.
- Detailed prices and P&L use two decimal places where applicable.
- Quantity supports up to 4 decimal places.
- Database prices use `NUMERIC(12,2)`.
- Database quantities use `NUMERIC(12,4)`.
- Database portfolio values use `NUMERIC(14,2)`.
- P&L percentages use `NUMERIC(7,2)`.
- Timestamps are PostgreSQL `TIMESTAMPTZ` UTC.
- IST conversion is UI-only.
- Positive P&L is green in custom portfolio cards.
- Negative P&L is red or native Streamlit red state.
- All virtual-trading AI output must be informational and not guaranteed advice.

## 25. AI and status copy

AI content must remain educational and non-guaranteeing.

Examples of required language:

- “Educational analysis only.”
- “Informational, not guaranteed predictions.”
- “Virtual Portfolio and actual Groww holdings are tracked separately.”
- “NSE delayed data possible.”
- “Paper trading only — virtual transactions never place Groww or brokerage orders.”

## 26. Known visual gaps

- Sector and market trends are placeholder content.
- Groww ETF classification relies on name/symbol heuristics; ambiguous holdings
  remain under Stocks.
- The default ETF research universe is a short fallback list.
- The app still contains emoji navigation icons instead of a complete Material Symbol system.
- Browser screenshot QA for the redesigned authenticated pages has not yet been
  performed.

## 27. Source and QA organization

- `app.py` and `dashboard.py` stay at the repository root as the supported
  Streamlit launch path and route coordinator.
- `ui/` contains the auth, layout, cached market-data access, dashboard,
  portfolio, market-intelligence, and virtual-portfolio renderers.
- Shared database, market-analysis, portfolio-data, and refresh modules stay
  at the root because the app and scheduled GitHub Actions runner import them.
- Automated QA scripts are grouped under `tests/`. Run unit/AppTest checks
  from the repository root with:
  `python -m unittest tests.qa_market_check tests.qa_dashboard_check tests.qa_database_check tests.qa_portfolio_check`.
- The Playwright browser check is `tests/qa_browser_check.py` and is run
  separately when a local app server is available.
