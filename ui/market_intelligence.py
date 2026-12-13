import logging

import streamlit as st

from market_data import _filter_universe
from .data import (
    analyse, etf_universe, mutual_fund_list, mutual_fund_nav,
    nse_universe, stock_candles,
)


def render_market_intelligence(stockagent_db) -> None:
    st.subheader("Market insights and trends", divider="blue")

    with st.expander("📈 NSE stock and ETF screener", True):
        st.write("Analyze a bounded stock or ETF universe using technical indicators.")
        asset_label = st.selectbox(
            "Research universe",
            ["Stocks", "ETFs"],
            key="screener_asset_type",
        )
        asset_type = "ETF" if asset_label == "ETFs" else "STOCK"
        universe = etf_universe() if asset_type == "ETF" else nse_universe()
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
                ranked = result.sort_values(["score", "month_pct"], ascending=False)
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
                        "volatility_pct", "score", "target_1m", "stop_loss", "action",
                    ]].round(2),
                    hide_index=True,
                    width="stretch",
                    alt=(
                        f"Ranked NSE {result_asset_label.lower()} with technical "
                        "scores and risk levels"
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
                history = stock_candles(chart_symbol, "6mo")
                if not history.empty:
                    frame = history[["Open", "High", "Low", "Close"]].reset_index()
                    frame["Date"] = frame["Date"].astype(str)
                    st.echarts_chart({
                        "tooltip": {"trigger": "axis"},
                        "dataZoom": [{"type": "inside"}, {"type": "slider"}],
                        "xAxis": {"type": "category", "data": frame["Date"].tolist()},
                        "yAxis": {"scale": True},
                        "series": [{
                            "type": "candlestick",
                            "name": chart_symbol,
                            "data": frame[["Open", "Close", "Low", "High"]].values.tolist(),
                        }],
                    }, alt=f"Six-month candlestick chart for {chart_symbol}", height=360)
    with st.expander("📊 Mutual fund performance", True):
        st.write("Analyze top-performing mutual funds and their risk metrics.")
        try:
            fund_data = mutual_fund_list()
            if fund_data.empty:
                st.warning("No mutual fund data available.")
            else:
                top_funds = fund_data.sort_values("returns", ascending=False).head(20)
                st.dataframe(top_funds[["name", "category", "returns", "risk", "nav"]], hide_index=True, width="stretch", alt="Top mutual funds by return")

                fund_choice = st.selectbox("Select a mutual fund", top_funds["code"].tolist(), format_func=lambda x: top_funds[top_funds["code"] == x]["name"].values[0])
                if st.button("Show NAV history", type="primary"):
                    with st.spinner("Fetching NAV history..."):
                        try:
                            nav_data, fund_name = mutual_fund_nav(fund_choice)
                            if nav_data.empty:
                                st.warning("No NAV data found for this fund.")
                            else:
                                st.line_chart(nav_data.set_index("date")["nav"], height=300, use_container_width=True)
                                st.success(f"Showing NAV history for {fund_name}")
                        except Exception as exc:
                            st.error(f"Error fetching NAV data: {exc}", icon=":material/error:")
        except Exception as exc:
            st.error(f"Error loading mutual fund data: {exc}", icon=":material/error:")

    with st.expander("🔍 Sector and market trends", True):
        st.write("Explore latest trends and insights across market sectors.")
        # Placeholder for future sector analysis features
        st.info("Sector analysis features coming soon!")
