import logging
import os
from html import escape

import pandas as pd
import streamlit as st

from market_data import (
    CURATED_TOP_STOCK_UNIVERSE,
    _filter_universe,
    enrich_stock_recommendations,
    rank_top_mutual_funds,
)
from .data import (
    analyse,
    etf_universe,
    mutual_fund_list,
    mutual_fund_nav,
    nse_universe,
    sector_index_performance,
    stock_candles,
)


def _format_candlestick_frame(history: pd.DataFrame) -> pd.DataFrame:
    if history is None or history.empty:
        return pd.DataFrame()
    frame = history.copy()
    if isinstance(frame.columns, pd.MultiIndex):
        frame.columns = frame.columns.get_level_values(0)
    required = ["Open", "High", "Low", "Close"]
    if not set(required).issubset(frame.columns):
        return pd.DataFrame()
    ohlc = frame[required].apply(pd.to_numeric, errors="coerce").dropna()
    if ohlc.empty:
        return pd.DataFrame()
    ohlc = ohlc.reset_index()
    date_col = ohlc.columns[0]
    ohlc["DateLabel"] = pd.to_datetime(ohlc[date_col], errors="coerce").dt.strftime("%Y-%m-%d")
    return ohlc.dropna(subset=["DateLabel"])


def _nav_period_return(nav_data: pd.DataFrame, months: int) -> float | None:
    if nav_data.empty:
        return None
    latest_date = nav_data["date"].iloc[-1]
    latest_nav = float(nav_data["nav"].iloc[-1])
    target_date = latest_date - pd.DateOffset(months=months)
    earlier = nav_data[nav_data["date"] <= target_date]
    if earlier.empty:
        return None
    basis = float(earlier["nav"].iloc[-1])
    return (latest_nav / basis - 1) * 100 if basis > 0 else None


def _render_top_stock_cards(top_df: pd.DataFrame) -> None:
    records = top_df.to_dict(orient="records")
    for start in range(0, len(records), 2):
        cols = st.columns(2)
        for col, rec in zip(cols, records[start:start + 2]):
            signal = str(rec.get("signal", "Watch"))
            tag_class = (
                "tag-buy" if signal in {"Strong setup", "Consider"}
                else "tag-sell" if signal == "Avoid"
                else "tag-hold"
            )
            why_text = escape(str(rec.get("why_choose", "")))
            sym = escape(str(rec.get("symbol", "")))
            hold = escape(str(rec.get("hold_days", "")))
            ai_badge = " · AI" if rec.get("ai_enriched") else ""
            col.markdown(
                f"""
                <div class="ai-signal-card" style="margin-bottom:12px">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
                    <div style="font-size:16px;font-weight:800;color:#0f172a">#{int(rec['rank'])} {sym}</div>
                    <span class="{tag_class}">{escape(signal)}{ai_badge} · {float(rec['confidence_pct']):.0f}%</span>
                  </div>
                  <div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:10px;font-size:12px">
                    <div><div style="color:#64748b">Current</div><div style="font-weight:700;color:#0f172a">₹{float(rec['price']):,.2f}</div></div>
                    <div><div style="color:#64748b">Target</div><div style="font-weight:700;color:#15803d">₹{float(rec['target_price']):,.2f}</div></div>
                    <div><div style="color:#64748b">Stop loss</div><div style="font-weight:700;color:#b91c1c">₹{float(rec['stop_loss']):,.2f}</div></div>
                    <div><div style="color:#64748b">Upside</div><div style="font-weight:700;color:#0284c7">+{float(rec['expected_upside_pct']):.1f}%</div></div>
                  </div>
                  <div style="font-size:11px;color:#475569;margin-top:8px"><b>Hold:</b> {hold} · <b>R/R:</b> {float(rec['risk_reward']):.2f}:1</div>
                  <div style="font-size:12px;color:#334155;margin-top:6px"><b>Why:</b> {why_text}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def _render_top_fund_cards(top_funds: pd.DataFrame) -> None:
    records = top_funds.to_dict(orient="records")
    for start in range(0, len(records), 2):
        cols = st.columns(2)
        for col, rec in zip(cols, records[start:start + 2]):
            ret_1y = rec.get("1Y %")
            cagr_3y = rec.get("3Y CAGR %")
            ret_1y_text = f"{float(ret_1y):+.1f}%" if pd.notna(ret_1y) else "N/A"
            cagr_text = f"{float(cagr_3y):+.1f}%" if pd.notna(cagr_3y) else "N/A"
            col.markdown(
                f"""
                <div class="ai-signal-card" style="margin-bottom:12px">
                  <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px">
                    <div style="font-size:14px;font-weight:800;color:#0f172a">#{int(rec['Rank'])} {escape(str(rec['Scheme']))}</div>
                    <span class="tag-buy">{float(rec['Confidence %']):.0f}%</span>
                  </div>
                  <div style="font-size:11px;color:#64748b;margin-top:2px">{escape(str(rec['Category']))} · Direct Growth · As of {escape(str(rec['As of']))}</div>
                  <div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:10px;font-size:12px">
                    <div><div style="color:#64748b">NAV</div><div style="font-weight:700;color:#0f172a">₹{float(rec['NAV (₹)']):,.2f}</div></div>
                    <div><div style="color:#64748b">1Y Target</div><div style="font-weight:700;color:#15803d">₹{float(rec['Target 1Y (₹)']):,.2f}</div></div>
                    <div><div style="color:#64748b">Review Stop</div><div style="font-weight:700;color:#b91c1c">₹{float(rec['Review Stop (₹)']):,.2f}</div></div>
                    <div><div style="color:#64748b">Est. 1Y</div><div style="font-weight:700;color:#0284c7">+{float(rec['Est. 1Y %']):.1f}%</div></div>
                  </div>
                  <div style="font-size:11px;color:#475569;margin-top:8px"><b>1Y:</b> {ret_1y_text} · <b>3Y CAGR:</b> {cagr_text} · <b>Hold:</b> {escape(str(rec['Hold period']))}</div>
                  <div style="font-size:12px;color:#334155;margin-top:6px"><b>Why:</b> {escape(str(rec['Why choose']))}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_market_intelligence(stockagent_db) -> None:
    st.subheader("Market insights and trends", divider="blue")
    st.caption(
        "Multi-factor technical and historical NAV research estimates (with optional Gemini AI notes). "
        "Target prices, holding days, upside %, and confidence % are informational — not guaranteed "
        "returns or personalized financial advice."
    )

    with st.expander("🏆 Top 10 AI-ranked stocks & mutual funds", True):
        top_stocks_tab, top_funds_tab = st.tabs(["Top 10 Stocks", "Top 10 Mutual Funds"])

        with top_stocks_tab:
            st.write(
                "Scans 60 liquid NSE large/mid-cap stocks across 12 factors (MA20/50/200, "
                "golden cross, RSI, MACD, 1M/3M/6M/1Y returns, Bollinger squeeze, volatility, "
                "and volume ratio). Stronger factor alignment scales the target upside higher."
            )
            use_gemini = bool(os.getenv("GEMINI_API_KEY", "").strip())
            if st.button(
                "Scan Top 10 Stocks" + (" (with Gemini AI)" if use_gemini else " (multi-factor)"),
                key="scan_top10_stocks",
                type="primary",
                width="stretch",
            ):
                with st.spinner("Scanning market factors and ranking Top 10 stocks..."):
                    try:
                        raw = analyse(CURATED_TOP_STOCK_UNIVERSE)
                        enriched = enrich_stock_recommendations(raw).head(10).copy()
                        if not enriched.empty:
                            enriched["ai_enriched"] = False
                            if use_gemini:
                                try:
                                    from portfolio_refresh import enrich_top_picks_with_gemini

                                    ai_notes = enrich_top_picks_with_gemini(
                                        enriched.to_dict(orient="records")
                                    )
                                    for idx, row in enriched.iterrows():
                                        sym = str(row["symbol"]).upper()
                                        if sym in ai_notes:
                                            enriched.at[idx, "why_choose"] = ai_notes[sym]["why_choose"]
                                            enriched.at[idx, "ai_enriched"] = True
                                except Exception:
                                    logging.warning("Gemini Top 10 enrichment skipped.")
                        st.session_state["top10_stocks_df"] = enriched
                    except Exception as exc:
                        st.error(f"Could not scan Top 10 stocks: {exc}", icon=":material/error:")

            top_stocks_df = st.session_state.get("top10_stocks_df")
            if top_stocks_df is not None:
                if top_stocks_df.empty:
                    st.warning("No usable stock history was returned. Try again in a moment.")
                else:
                    display_cols = [
                        "rank", "symbol", "price", "target_price", "stop_loss",
                        "expected_upside_pct", "risk_reward", "hold_days",
                        "confidence_pct", "signal", "why_choose",
                    ]
                    table_df = top_stocks_df[display_cols].rename(columns={
                        "rank": "Rank",
                        "symbol": "Symbol",
                        "price": "Current ₹",
                        "target_price": "Target ₹",
                        "stop_loss": "Stop loss ₹",
                        "expected_upside_pct": "Upside %",
                        "risk_reward": "R/R",
                        "hold_days": "Hold period",
                        "confidence_pct": "Confidence %",
                        "signal": "Signal",
                        "why_choose": "Why choose",
                    })
                    st.dataframe(table_df, hide_index=True, width="stretch", alt="Top 10 multi-factor ranked NSE stocks")
                    _render_top_stock_cards(top_stocks_df)

                    pick_symbol = st.selectbox(
                        "Add a Top 10 stock to watchlist",
                        top_stocks_df["symbol"].tolist(),
                        key="top10_watch_symbol",
                    )
                    if st.button("Watch Top 10 stock", key="top10_watch_button"):
                        if stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id"):
                            row = top_stocks_df.loc[top_stocks_df["symbol"] == pick_symbol].iloc[0]
                            try:
                                stockagent_db.add_watchlist_item(
                                    st.session_state["user_id"],
                                    pick_symbol,
                                    pick_symbol,
                                    "STOCK",
                                    notes=f"Top 10 pick ({row['hold_days']}): {row['why_choose']}"[:500],
                                    target_buy_price=float(row["price"]),
                                )
                                st.success(f"{pick_symbol} saved to your watchlist.")
                            except Exception as exc:
                                st.warning(f"Could not save watchlist item: {exc}")
                        else:
                            st.info("Configure DATABASE_URL to persist watchlists.")
            else:
                st.info("Click **Scan Top 10 Stocks** to run a live multi-factor market scan.")

        with top_funds_tab:
            st.write(
                "Evaluates curated Indian **Direct Plan Growth** mutual funds from real MFAPI NAV "
                "histories using 1Y return, 3Y CAGR, 6M momentum, annualized volatility, and 1Y max drawdown."
            )
            if st.button(
                "Scan Top 10 Mutual Funds",
                key="scan_top10_funds",
                type="primary",
                width="stretch",
            ):
                with st.spinner("Fetching real MFAPI NAV histories and ranking Top 10 funds..."):
                    try:
                        schemes = mutual_fund_list()
                        top_funds = rank_top_mutual_funds(schemes, mutual_fund_nav)
                        st.session_state["top10_funds_df"] = top_funds
                    except Exception as exc:
                        st.error(f"Could not scan Top 10 mutual funds: {exc}", icon=":material/error:")

            top_funds_df = st.session_state.get("top10_funds_df")
            if top_funds_df is not None:
                if top_funds_df.empty:
                    st.warning("Mutual-fund NAV histories were unavailable. Try again shortly.")
                else:
                    st.dataframe(
                        top_funds_df[[
                            "Rank", "Scheme", "Category", "NAV (₹)", "Target 1Y (₹)",
                            "Review Stop (₹)", "Est. 1Y %", "1Y %", "3Y CAGR %",
                            "Vol %", "Max DD %", "Hold period", "Confidence %", "Why choose",
                        ]],
                        hide_index=True,
                        width="stretch",
                        alt="Top 10 Direct Growth mutual funds ranked by risk-adjusted MFAPI history",
                    )
                    _render_top_fund_cards(top_funds_df)
            else:
                st.info("Click **Scan Top 10 Mutual Funds** to rank Direct Growth schemes using live MFAPI NAV data.")

    with st.expander("📈 NSE stock and ETF screener", True):
        st.write("Analyze a bounded stock or ETF universe using technical indicators.")
        asset_label = st.selectbox(
            "Research universe",
            ["Stocks", "ETFs"],
            key="screener_asset_type",
        )
        asset_type = "ETF" if asset_label == "ETFs" else "STOCK"
        universe_error = None
        try:
            universe = etf_universe() if asset_type == "ETF" else nse_universe()
        except Exception as exc:
            logging.warning("Could not load %s universe (%s).", asset_label, type(exc).__name__)
            universe = []
            universe_error = "The NSE symbol list could not be loaded right now. Try again shortly."
        if universe_error:
            st.warning(universe_error)
        search = st.text_input("Search symbol", placeholder="Example: RELIANCE", key="screener_search")
        scan_size = st.selectbox(
            "Scan size", [50, 100, 200], index=0, key="screener_scan_size"
        )
        limit = st.slider(
            "Results limit",
            5,
            100,
            20,
            key="screener_result_limit",
            help="Max number of results to display",
        )
        st.caption(
            f"Click scan to analyze up to {scan_size} matching {asset_label.lower()}, "
            "not the full universe."
        )
        scan_assets = st.button(
            f"Scan {asset_label.lower()}",
            key="screener_scan_button",
            type="primary",
            width="stretch",
            disabled=not universe,
        )

        if scan_assets:
            st.session_state.pop("screener_scan_result", None)
            with st.spinner(f"Scanning {asset_label.lower()}..."):
                try:
                    symbols = _filter_universe(universe, search, scan_size)
                    st.session_state["screener_scan_result"] = analyse(tuple(symbols))
                    st.session_state["screener_scan_details"] = {
                        "query": search,
                        "scanned": len(symbols),
                        "asset_type": asset_type,
                        "asset_label": asset_label,
                    }
                except Exception as exc:
                    st.error(
                        f"Error analyzing {asset_label.lower()}: {exc}",
                        icon=":material/error:",
                    )

        result = st.session_state.get("screener_scan_result")
        if result is not None:
            details = st.session_state.get("screener_scan_details", {})
            result_asset_type = details.get("asset_type", asset_type)
            result_asset_label = details.get("asset_label", asset_label)
            if result.empty:
                st.warning(f"No {result_asset_label.lower()} returned usable price history.")
            else:
                enriched_scan = enrich_stock_recommendations(result)
                ranked = enriched_scan.sort_values(["confidence_pct", "score", "month_pct"], ascending=False)
                if limit < len(ranked):
                    ranked = ranked.head(limit)
                st.caption(
                    f"Last scan: {details.get('scanned', len(result))} "
                    f"{result_asset_label.lower()} analyzed"
                    f" • showing top {len(ranked)}; click scan again to apply changed inputs"
                )
                st.dataframe(
                    ranked[[
                        "symbol", "price", "today_pct", "month_pct", "rsi",
                        "volatility_pct", "score", "confidence_pct", "target_price",
                        "stop_loss", "expected_upside_pct", "hold_days", "signal", "why_choose",
                    ]].round(2),
                    hide_index=True,
                    width="stretch",
                    alt=(
                        f"Ranked NSE {result_asset_label.lower()} with technical "
                        "scores, upside, holding days, and risk levels"
                    ),
                )

                watch_symbol = st.selectbox(
                    f"Add ranked {result_asset_label.lower()} to watchlist",
                    ranked["symbol"].tolist(),
                    key="watchlist_symbol_screener",
                )
                if st.button(
                    f"Watch selected {result_asset_label.lower()}",
                    key="watch_selected_screener_asset",
                    type="secondary",
                    width="content",
                ):
                    if stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id"):
                        try:
                            stockagent_db.add_watchlist_item(
                                st.session_state["user_id"],
                                watch_symbol,
                                watch_symbol,
                                result_asset_type,
                            )
                            st.success(f"{watch_symbol} saved to your watchlist.")
                        except Exception as exc:
                            st.warning(f"Could not save watchlist item: {exc}")
                    else:
                        st.info("Configure DATABASE_URL to persist watchlists across sessions.")

                chart_symbol = st.selectbox(
                    "Open six-month candlestick chart",
                    ranked["symbol"].tolist(),
                    key="market_chart_symbol",
                )
                try:
                    history = stock_candles(chart_symbol, "6mo")
                    frame = _format_candlestick_frame(history)
                except Exception as exc:
                    logging.warning("Could not load chart for %s (%s).", chart_symbol, type(exc).__name__)
                    frame = pd.DataFrame()
                if not frame.empty:
                    st.echarts_chart({
                        "tooltip": {"trigger": "axis"},
                        "dataZoom": [{"type": "inside"}, {"type": "slider"}],
                        "xAxis": {"type": "category", "data": frame["DateLabel"].tolist()},
                        "yAxis": {"scale": True},
                        "series": [{
                            "type": "candlestick",
                            "name": chart_symbol,
                            "data": frame[["Open", "Close", "Low", "High"]].round(2).values.tolist(),
                        }],
                    }, alt=f"Six-month candlestick chart for {chart_symbol}", height=360)
                else:
                    st.info(f"Six-month candlestick history is unavailable for {chart_symbol}.")

    with st.expander("📊 Mutual fund performance", True):
        st.write("Search Indian mutual-fund schemes from MFAPI and inspect historical NAV trends.")
        try:
            fund_data = mutual_fund_list()
            if fund_data.empty:
                st.warning("No mutual fund data available.")
            else:
                fund_query = st.text_input(
                    "Search mutual fund scheme",
                    placeholder="Example: Parag Parikh, Nifty 50 Index, HDFC Flexi Cap",
                    key="mf_search_query",
                ).strip()
                filtered_funds = fund_data
                if fund_query:
                    mask = fund_data["name"].str.contains(
                        fund_query, case=False, regex=False, na=False
                    ) | fund_data["code"].str.contains(
                        fund_query, case=False, regex=False, na=False
                    )
                    filtered_funds = fund_data[mask]
                display_funds = filtered_funds.head(50)
                if display_funds.empty:
                    st.info(f"No mutual-fund schemes matched \"{fund_query}\".")
                else:
                    st.caption(
                        f"Showing {len(display_funds)} of {len(filtered_funds):,} matching scheme(s) "
                        "from MFAPI. Select a scheme to calculate NAV history and returns."
                    )
                    st.dataframe(
                        display_funds.rename(
                            columns={"code": "Scheme code", "name": "Scheme name"}
                        )[["Scheme code", "Scheme name"]],
                        hide_index=True,
                        width="stretch",
                        alt="Matching mutual fund schemes from MFAPI",
                    )

                    code_to_name = dict(zip(display_funds["code"], display_funds["name"]))
                    fund_choice = st.selectbox(
                        "Select a mutual fund",
                        display_funds["code"].tolist(),
                        format_func=lambda code: f"{code_to_name.get(code, code)} ({code})",
                        key="mf_selected_code",
                    )
                    if st.button("Show NAV history", type="primary", key="mf_show_nav"):
                        with st.spinner("Fetching NAV history..."):
                            try:
                                nav_data, fund_name = mutual_fund_nav(fund_choice)
                                if nav_data.empty:
                                    st.warning("No NAV data found for this fund.")
                                else:
                                    latest_nav = float(nav_data["nav"].iloc[-1])
                                    latest_date = nav_data["date"].iloc[-1]
                                    metric_cols = st.columns(5)
                                    metric_cols[0].metric(
                                        "Latest NAV",
                                        f"₹{latest_nav:,.4f}",
                                        f"As of {latest_date:%d %b %Y}",
                                        delta_color="off",
                                        border=True,
                                    )
                                    for col, (label, months) in zip(
                                        metric_cols[1:],
                                        (("1M return", 1), ("3M return", 3), ("6M return", 6), ("1Y return", 12)),
                                    ):
                                        ret = _nav_period_return(nav_data, months)
                                        col.metric(
                                            label,
                                            f"{ret:+.2f}%" if ret is not None else "N/A",
                                            border=True,
                                        )
                                    st.line_chart(
                                        nav_data.set_index("date")["nav"],
                                        height=300,
                                        width="stretch",
                                        alt=f"Historical NAV chart for {fund_name or fund_choice}",
                                    )
                                    st.caption(
                                        f"Source: MFAPI · {fund_name or code_to_name.get(fund_choice, fund_choice)}. "
                                        "Historical returns are informational only."
                                    )
                            except Exception as exc:
                                st.error(f"Error fetching NAV data: {exc}", icon=":material/error:")
        except Exception as exc:
            st.error(f"Error loading mutual fund data: {exc}", icon=":material/error:")

    with st.expander("🔍 Sector and market trends", False):
        st.write("Live NSE sector index returns and moving-average trend direction (Yahoo Finance).")
        if st.button("Load live sector trends", key="load_sector_trends", type="secondary"):
            with st.spinner("Fetching NSE sector indices..."):
                try:
                    st.session_state["sector_trends_df"] = sector_index_performance()
                except Exception as exc:
                    st.error(f"Could not load sector trends: {exc}", icon=":material/error:")
        sector_df = st.session_state.get("sector_trends_df")
        if sector_df is not None:
            if sector_df.empty:
                st.warning("Sector index quotes are currently unavailable.")
            else:
                st.dataframe(sector_df, hide_index=True, width="stretch", alt="NSE sector index returns and trends")
                chart_df = sector_df.dropna(subset=["1M %"]).set_index("Sector")[["1M %"]]
                if not chart_df.empty:
                    st.bar_chart(chart_df, height=260, width="stretch", alt="1-month NSE sector returns")
        else:
            st.info("Click **Load live sector trends** to inspect current sector strength.")
