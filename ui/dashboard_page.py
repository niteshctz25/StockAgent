import logging

import streamlit as st

from portfolio_data import portfolio_totals


def render_dashboard(stockagent_db) -> None:
    st.subheader("Your portfolio at a glance", divider="blue")
    current_user_id = st.session_state.get("user_id")
    imports_available = bool(
        stockagent_db and stockagent_db.database_url() and current_user_id
    )
    saved_holdings = []
    portfolio_load_failed = False
    if imports_available:
        try:
            dashboard_imports = stockagent_db.get_user_portfolio_imports(current_user_id)
            saved_holdings = [
                holding
                for imported_file in dashboard_imports.values()
                for holding in imported_file["holdings"]
            ]
        except Exception:
            logging.exception("Could not load the signed-in user's portfolio summary")
            portfolio_load_failed = True

    portfolio_columns = st.columns(4)
    if portfolio_load_failed:
        for metric, label in zip(
            portfolio_columns,
            ("Invested", "Saved value", "Unrealized P&L", "Holdings"),
        ):
            metric.metric(label, "Unavailable", border=True)
    elif saved_holdings:
        totals = portfolio_totals(saved_holdings)
        portfolio_columns[0].metric(
            "Invested", f"₹{totals['invested']:,.0f}", border=True
        )
        portfolio_columns[1].metric(
            "Saved portfolio value", f"₹{totals['current_value']:,.0f}", border=True
        )
        portfolio_columns[2].metric(
            "Unrealized P&L",
            f"₹{totals['pnl']:,.0f}",
            f"{totals['pnl_pct']:.2f}%",
            border=True,
        )
        portfolio_columns[3].metric(
            "Holdings", len(saved_holdings), border=True
        )
        st.caption(
            "Values use your latest saved Groww statement or successful refresh; "
            "they may be delayed or stale."
        )
    elif imports_available:
        st.info("No Groww holdings saved yet. Import your stock or mutual-fund statements in My Portfolio.")
    else:
        st.info("Sign in with PostgreSQL enabled to view your saved Groww portfolio.")

    st.subheader("Virtual portfolio", divider="blue")
    virtual_invested = 0.0
    active_positions = 0
    virtual_summary_available = bool(
        stockagent_db and stockagent_db.database_url() and current_user_id
    )
    if virtual_summary_available:
        try:
            positions = stockagent_db.get_virtual_positions(current_user_id)
            active_positions = len(positions)
            virtual_invested = sum(float(position["cost_basis"]) for position in positions)
        except Exception:
            logging.exception("Could not load the signed-in user's virtual portfolio summary")
            virtual_summary_available = False

    virtual_columns = st.columns(3)
    if virtual_summary_available:
        virtual_columns[0].metric(
            "Virtual invested", f"₹{virtual_invested:,.0f}", border=True
        )
        virtual_columns[1].metric(
            "Active virtual positions", active_positions, border=True
        )
        virtual_columns[2].metric(
            "Execution mode", "Paper only", border=True
        )
    else:
        st.info("Virtual portfolio data is unavailable until PostgreSQL is configured.")
    st.caption(
        "Real Groww holdings and virtual paper-trading positions are stored and "
        "reported separately. Virtual trades never submit brokerage orders."
    )

    st.subheader("Quick actions", divider="blue")
    action_cols = st.columns(3)
    with action_cols[0]:
        if st.button("💼  Import or refresh Groww statements", key="dash_qa_portfolio", width="stretch"):
            st.session_state["active_nav"] = "My Portfolio"
            st.rerun()
    with action_cols[1]:
        if st.button("🧪  Open Virtual Portfolio", key="dash_qa_virtual", width="stretch"):
            st.session_state["active_nav"] = "Virtual Portfolio"
            st.rerun()
    with action_cols[2]:
        if st.button("✨  Explore Market Intelligence", key="dash_qa_markets", width="stretch"):
            st.session_state["active_nav"] = "Market Intelligence"
            st.rerun()
