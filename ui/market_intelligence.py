import logging

import pandas as pd
import streamlit as st

from market_data import _filter_universe
from .data import (
    analyse, etf_universe, mutual_fund_list, mutual_fund_nav,
    nse_universe, stock_candles,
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
        st.write("Explore latest trends and insights across market sectors.")
        st.info("Sector analysis features coming soon!")
