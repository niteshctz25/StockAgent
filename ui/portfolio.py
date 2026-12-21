import logging
import re

import pandas as pd
import streamlit as st

from portfolio_data import parse_groww_export, portfolio_totals
from .constants import IST
from .data import nse_security_master


def render_portfolio_imports(stockagent_db) -> None:
    st.subheader("Saved Groww statements", divider="blue")
    refresh_notice = st.session_state.pop("portfolio_refresh_notice", None)
    if refresh_notice:
        if refresh_notice["status"] == "PARTIAL":
            st.warning(refresh_notice["message"])
        else:
            st.success(refresh_notice["message"])
    current_user_id = st.session_state.get("user_id")
    database_ready = bool(
        stockagent_db and stockagent_db.database_url() and current_user_id
    )
    uploaded_files = st.file_uploader(
        "Upload Groww stock and mutual-fund statements",
        type=["csv", "xlsx"],
        accept_multiple_files=True,
        key="groww_portfolio_files",
        help="You can select both the stock holdings statement and mutual-fund report together.",
    )
    if not database_ready:
        st.error("Sign in with PostgreSQL enabled to save portfolio imports.")
    if st.button(
        "Import or replace selected statements",
        key="import_groww_statements",
        type="primary",
        disabled=not uploaded_files or not database_ready,
    ):
        imported = 0
        failures = 0
        master = None
        seen_asset_types = set()
        for index, uploaded_file in enumerate(uploaded_files, start=1):
            try:
                file_bytes = uploaded_file.getvalue()
                if master is None:
                    try:
                        master = nse_security_master()
                    except Exception as exc:
                        logging.error(
                            "NSE security mapping unavailable during import (%s).",
                            type(exc).__name__,
                        )
                        master = pd.DataFrame(columns=["symbol", "name", "series", "isin"])
                parsed = parse_groww_export(
                    file_bytes, uploaded_file.name, master if not master.empty else None
                )
                if parsed["asset_type"] in seen_asset_types:
                    raise ValueError(
                        "Select no more than one statement for each asset type."
                    )
                if parsed["asset_type"] == "STOCK" and master.empty:
                    st.warning(
                        "Stock names and statement P&L were imported, but symbol "
                        "mapping could not be refreshed. Automatic price updates "
                        "will need a successful NSE reference-data fetch."
                    )
                changed = stockagent_db.save_user_portfolio_import(
                    current_user_id,
                    parsed["asset_type"],
                    parsed["holdings"],
                    parsed["source_hash"],
                    parsed["source_as_of"],
                )
                seen_asset_types.add(parsed["asset_type"])
                imported += 1
                if not changed:
                    st.info(f"Selected file {index} is already the saved version.")
            except Exception as exc:
                failures += 1
                logging.error(
                    "Portfolio file import %d failed (%s).",
                    index,
                    type(exc).__name__,
                )
                if isinstance(exc, ValueError):
                    st.error(f"Could not import selected file {index}: {exc}")
                else:
                    st.error(
                        f"Could not save selected file {index}. Check the PostgreSQL "
                        "connection and try again."
                    )

        if imported:
            try:
                saved_imports = stockagent_db.get_user_portfolio_imports(
                    current_user_id
                )
                saved_holdings = [
                    holding
                    for imported_file in saved_imports.values()
                    for holding in imported_file["holdings"]
                ]
                totals = portfolio_totals(saved_holdings)
                stockagent_db.save_portfolio_snapshot(
                    current_user_id,
                    "groww_upload",
                    saved_holdings,
                    totals["invested"],
                    totals["current_value"],
                    totals["pnl"],
                    totals["pnl_pct"],
                )
            except Exception as exc:
                logging.error(
                    "Imported portfolio snapshot could not be saved (%s).",
                    type(exc).__name__,
                )
                st.warning(
                    "The imported file is saved, but its combined portfolio snapshot "
                    "could not be recorded."
                )
            st.success(
                f"Saved {imported} statement file(s) to your account. "
                "Re-upload an updated or original statement anytime to reset values "
                "back to your Groww export."
            )
        if failures and not imported:
            st.info("No statement files were imported.")

    if not database_ready:
        return
    try:
        saved_imports = stockagent_db.get_user_portfolio_imports(current_user_id)
    except Exception as exc:
        logging.error(
            "Saved portfolio imports could not be loaded (%s).", type(exc).__name__
        )
        st.error("Saved portfolio holdings could not be loaded from PostgreSQL.")
        return

    holdings = [
        holding
        for imported_file in saved_imports.values()
        for holding in imported_file["holdings"]
    ]
    if not holdings:
        st.info("Upload your stock and/or mutual-fund holdings reports to begin.")
        return

    totals = portfolio_totals(holdings)
    with st.container(horizontal=True):
        st.metric("Invested", f"₹{totals['invested']:,.2f}", border=True)
        st.metric("Current value", f"₹{totals['current_value']:,.2f}", border=True)
        st.metric(
            "Unrealized P&L",
            f"₹{totals['pnl']:,.2f}",
            f"{totals['pnl_pct']:.2f}%",
            border=True,
        )

    stock_holdings = saved_imports.get("STOCK", {}).get("holdings", [])
    fund_holdings = saved_imports.get("MUTUAL_FUND", {}).get("holdings", [])
    etf_holdings = []
    ordinary_stocks = []
    for holding in stock_holdings:
        if re.search(
            r"\bETF\b|\bBEES\b|BEES$",
            f"{holding.get('name', '')} {holding.get('symbol', '')}",
            flags=re.IGNORECASE,
        ):
            etf_holdings.append(holding)
        else:
            ordinary_stocks.append(holding)

    def render_holdings_table(rows, label, imported_file=None):
        if not rows:
            st.info(f"No {label.lower()} are present in the saved statements.")
            return
        group_totals = portfolio_totals(rows)
        st.caption(
            f"Invested ₹{group_totals['invested']:,.2f} · "
            f"Saved value ₹{group_totals['current_value']:,.2f} · "
            f"P&L ₹{group_totals['pnl']:,.2f} "
            f"({group_totals['pnl_pct']:.2f}%)"
        )
        display_rows = []
        for holding in rows:
            invested = float(holding["invested"])
            display_rows.append({
                "Name": holding["name"],
                "Symbol": holding.get("symbol") or "Unmapped",
                "Units": holding["quantity"],
                "Average cost": holding["avg_price"],
                "Current price / NAV": holding.get("current_price"),
                "Invested": invested,
                "Current value": holding["current_value"],
                "P&L": holding["pnl"],
                "Return %": (
                    float(holding["pnl"]) / invested * 100 if invested else 0.0
                ),
                "Price status": holding.get("quote_status", "statement"),
            })
        holdings_frame = pd.DataFrame(display_rows)
        numeric_cols = [
            "Units", "Average cost", "Current price / NAV",
            "Invested", "Current value", "P&L", "Return %",
        ]
        for col in numeric_cols:
            holdings_frame[col] = pd.to_numeric(holdings_frame[col], errors="coerce").round(2)
        styled_holdings = holdings_frame.style.map(
            lambda value: (
                "color: #64748b" if pd.isna(value)
                else "color: #15803d" if value > 0
                else "color: #b91c1c" if value < 0
                else "color: #64748b"
            ),
            subset=["P&L", "Return %"],
        )
        st.dataframe(
            styled_holdings,
            hide_index=True,
            width="stretch",
            alt=f"Saved {label.lower()} holdings, valuation, and profit or loss",
        )
        if imported_file:
            uploaded_at = imported_file.get("uploaded_at")
            refreshed_at = imported_file.get("refreshed_at")
            if uploaded_at:
                uploaded_time = pd.Timestamp(uploaded_at)
                if uploaded_time.tzinfo is None:
                    uploaded_time = uploaded_time.tz_localize("UTC")
                uploaded_time = uploaded_time.tz_convert(IST)
                st.caption(f"Statement saved {uploaded_time:%d %b %Y, %I:%M %p IST}")
            source_as_of = imported_file.get("source_as_of")
            if source_as_of:
                st.caption(
                    f"Statement values are as of {pd.Timestamp(source_as_of):%d %b %Y}"
                )
            if refreshed_at:
                refreshed_time = pd.Timestamp(refreshed_at)
                if refreshed_time.tzinfo is None:
                    refreshed_time = refreshed_time.tz_localize("UTC")
                refreshed_time = refreshed_time.tz_convert(IST)
                st.caption(
                    f"Market values last refreshed "
                    f"{refreshed_time:%d %b %Y, %I:%M %p IST}"
                )

    all_holdings_tab, stocks_tab, etfs_tab, funds_tab = st.tabs(
        ["All holdings", "Stocks", "ETFs", "Mutual funds"]
    )
    with all_holdings_tab:
        render_holdings_table(holdings, "All holdings")
    with stocks_tab:
        render_holdings_table(
            ordinary_stocks, "Stocks", saved_imports.get("STOCK")
        )
    with etfs_tab:
        st.caption(
            "ETFs are identified conservatively from names or symbols containing "
            "ETF/BEES; unmatched exchange-traded funds may remain under Stocks."
        )
        render_holdings_table(etf_holdings, "ETFs", saved_imports.get("STOCK"))
    with funds_tab:
        render_holdings_table(
            fund_holdings, "Mutual funds", saved_imports.get("MUTUAL_FUND")
        )

    st.caption(
        "Portfolio amounts and P&L are calculated locally from your saved quantities, "
        "cost basis, and latest available prices/NAV. Quotes may be delayed; this app "
        "does not place Groww orders."
    )
    st.subheader("Daily analysis", divider="blue")
    st.caption(
        "Weekday reports are scheduled for 8:30 AM IST (pre-market) and "
        "9:30 AM IST (intraday). You can also run one manually."
    )
    refresh_mode = st.selectbox(
        "Analysis mode",
        ["MORNING", "INTRADAY"],
        format_func=lambda value: (
            "Pre-market plus 1/2/3/6-month and 1-year view"
            if value == "MORNING"
            else "Intraday plus 1/2/3/6-month and 1-year view"
        ),
        key="portfolio_refresh_mode",
    )
    if st.button(
        "Refresh prices and run AI analysis",
        key="refresh_portfolio_ai",
        type="primary",
    ):
        try:
            from portfolio_refresh import refresh_user_portfolio

            with st.spinner("Refreshing market data and generating the report..."):
                result = refresh_user_portfolio(current_user_id, refresh_mode)
            message = (
                "Refresh completed with limitations. "
                + " ".join(result["warnings"])
                if result["status"] == "PARTIAL"
                else "Portfolio prices and AI report refreshed."
            )
            st.session_state["portfolio_refresh_notice"] = {
                "status": result["status"],
                "message": message,
            }
            st.rerun()
        except Exception as exc:
            logging.error(
                "Manual portfolio analysis failed (%s).", type(exc).__name__
            )
            if isinstance(exc, ValueError):
                st.error(str(exc))
            else:
                st.error(
                    "Portfolio refresh failed. Check database and market-data "
                    "service availability, then try again."
                )

    try:
        latest_report = stockagent_db.get_latest_portfolio_ai_report(
            current_user_id
        )
    except Exception as exc:
        logging.error("Latest AI report could not be loaded (%s).", type(exc).__name__)
        st.error("The latest AI report could not be loaded.")
        return
    if not latest_report:
        st.info(
            "No AI report is saved yet. Add GEMINI_API_KEY to the app's private "
            "secrets, then run a refresh."
        )
        return

    generated_at = pd.Timestamp(latest_report["generated_at"])
    if generated_at.tzinfo is None:
        generated_at = generated_at.tz_localize("UTC")
    generated_at = generated_at.tz_convert(IST)
    st.caption(
        f"Latest {latest_report['run_type'].lower()} report · "
        f"{generated_at:%d %b %Y, %I:%M %p IST}"
    )
    if latest_report["market_summary"]:
        st.write(latest_report["market_summary"])
    report_rows = [
        {
            "Name": item["name"],
            "Symbol": item["symbol"],
            "Portfolio": "Held" if item["held"] else "New candidate",
            "Recommendation": item["recommendation"],
            "Confidence": item["confidence_score"],
            "Intraday": item["intraday_action"],
            "Target 1M": item["target_1m"],
            "Target 2M": item["target_2m"],
            "Target 3M": item["target_3m"],
            "Target 6M": item["target_6m"],
            "Target 1Y": item["target_1y"],
        }
        for item in latest_report["recommendations"]
    ]
    report_frame = pd.DataFrame(report_rows)
    for col in ("Confidence", "Target 1M", "Target 2M", "Target 3M", "Target 6M", "Target 1Y"):
        if col in report_frame.columns:
            report_frame[col] = pd.to_numeric(report_frame[col], errors="coerce").round(2)
    st.dataframe(
        report_frame,
        hide_index=True,
        width="stretch",
        alt="AI research ratings and price targets for held holdings and new stock candidates",
    )
    with st.expander("AI rationale and risk notes"):
        for item in latest_report["recommendations"]:
            st.markdown(f"**{item['name']} ({item['symbol']})**")
            st.write(item["rationale"])
    st.caption(
        "AI-generated estimates are uncertain, are not financial advice, and do "
        "not guarantee future returns. New-stock candidates are a research shortlist, "
        "not instructions to buy."
    )
