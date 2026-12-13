import logging
from datetime import datetime

import pandas as pd
import streamlit as st

from .constants import IST
from .data import live_prices


def render_virtual_portfolio(stockagent_db) -> None:
    st.subheader("Virtual Portfolio", divider="blue")
    st.caption("Paper trading only — virtual transactions never place Groww or brokerage orders.")

    if "virtual_transactions" not in st.session_state:
        st.session_state.virtual_transactions = []

    virtual_positions = []
    virtual_transactions = []
    if stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id"):
        try:
            virtual_positions = stockagent_db.get_virtual_positions(st.session_state["user_id"])
            virtual_transactions = stockagent_db.get_virtual_transactions(st.session_state["user_id"])
        except Exception:
            logging.exception("Could not load the virtual portfolio")
            st.error("The virtual portfolio could not be loaded. Please try again later.")
            st.stop()
    else:
        virtual_transactions = st.session_state.virtual_transactions

    invested = sum(float(p["cost_basis"]) for p in virtual_positions)
    current_value = 0.0
    unrealized_pnl = 0.0
    for p in virtual_positions:
        qty = float(p["remaining_quantity"])
        cost = float(p["cost_basis"])
        ltp = live_prices((p["symbol"],)).get(p["symbol"])
        value = qty * float(ltp) if ltp is not None else cost
        current_value += value
        unrealized_pnl += value - cost
    realized_pnl = sum(
        float(tx["realized_pnl"])
        for tx in virtual_transactions
        if tx.get("realized_pnl") is not None
    )
    total_pnl = realized_pnl + unrealized_pnl
    return_pct = total_pnl / invested * 100 if invested else 0

    a1, a2, a3, a4 = st.columns(4)
    a1.metric("Virtual investment", f"₹{invested:,.0f}", border=True)
    a2.metric("Current value", f"₹{current_value:,.0f}", border=True)
    a3.metric("Realized P&L", f"₹{realized_pnl:,.0f}", border=True)
    a4.metric("Unrealized P&L", f"₹{unrealized_pnl:,.0f}", border=True)
    b1, b2, b3, b4 = st.columns(4)
    b1.metric("Total P&L", f"₹{total_pnl:,.0f}", f"{return_pct:.2f}%", border=True)
    b2.metric("Active positions", len(virtual_positions), border=True)
    closed_positions = len({
        (tx["symbol"], tx["exchange"])
        for tx in virtual_transactions
        if tx["transaction_type"] == "SELL"
    })
    b3.metric("Closed positions", closed_positions, border=True)
    b4.metric("Transactions", len(virtual_transactions), border=True)

    performance_period = st.segmented_control(
        "Performance period", ["1 Week", "1 Month", "3 Months", "6 Months", "1 Year", "All Time"],
        default="All Time",
    )
    if virtual_transactions:
        period_days = {"1 Week": 7, "1 Month": 30, "3 Months": 90, "6 Months": 180, "1 Year": 365}
        transaction_frame = pd.DataFrame(virtual_transactions).copy()
        transaction_frame["transaction_date"] = pd.to_datetime(
            transaction_frame["transaction_date"], errors="coerce"
        )
        if performance_period != "All Time" and performance_period in period_days:
            cutoff = pd.Timestamp.now(tz="UTC").tz_localize(None) - pd.Timedelta(
                days=period_days[performance_period]
            )
            transaction_frame = transaction_frame[
                transaction_frame["transaction_date"].notna()
                & (transaction_frame["transaction_date"] >= cutoff)
            ]
        realized_frame = transaction_frame[
            transaction_frame["transaction_type"] == "SELL"
        ].copy()
        if "realized_pnl" in realized_frame.columns:
            realized_frame["realized_pnl"] = pd.to_numeric(
                realized_frame["realized_pnl"], errors="coerce"
            ).fillna(0)
            if not realized_frame.empty:
                chart_frame = realized_frame.sort_values("transaction_date").set_index(
                    "transaction_date"
                )[["realized_pnl"]].cumsum()
                st.line_chart(chart_frame, height=220)

    buy_tab, sell_tab, holdings_tab, history_tab = st.tabs(["Buy", "Sell", "Holdings", "Transaction history"])

    with buy_tab:
        with st.form("virtual_buy_form"):
            c1, c2 = st.columns(2)
            symbol = c1.text_input("Stock symbol", placeholder="RELIANCE").strip().upper()
            exchange = c2.segmented_control("Exchange", ["NSE", "BSE"], default="NSE")
            c3, c4 = st.columns(2)
            purchase_date = c3.date_input("Purchase date", value=datetime.now(IST).date())
            purchase_price = c4.number_input("Purchase price (₹)", min_value=0.01, value=100.0, step=1.0)
            c5, c6 = st.columns(2)
            quantity = c5.number_input("Quantity", min_value=0.0001, value=1.0, step=1.0)
            brokerage = c6.number_input("Brokerage / charges (₹)", min_value=0.0, value=0.0, step=10.0)
            other_charges = st.number_input("Other transaction charges (₹)", min_value=0.0, value=0.0, step=10.0)
            notes = st.text_area("Investment notes", placeholder="Why are you testing this position?")
            confirm = st.form_submit_button("Confirm Virtual Purchase", type="primary", width="stretch")

        if confirm:
            if not symbol:
                st.error("Enter a stock symbol.")
            else:
                gross = float(quantity) * float(purchase_price)
                total = gross + float(brokerage) + float(other_charges)
                if stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id"):
                    try:
                        stockagent_db.virtual_buy(
                            st.session_state["user_id"], symbol, symbol, exchange,
                            purchase_date, float(quantity), float(purchase_price),
                            float(brokerage), float(other_charges), notes,
                        )
                        st.success(f"Virtual purchase saved: {quantity:g} × {symbol} for ₹{total:,.2f}")
                    except ValueError as exc:
                        st.error(f"Virtual purchase failed: {exc}")
                    except Exception:
                        logging.exception("Virtual purchase could not be saved")
                        st.error("Virtual purchase could not be saved. Please try again later.")
                else:
                    st.session_state.virtual_transactions.append({
                        "stock_symbol": symbol, "stock_name": symbol, "exchange": exchange,
                        "transaction_type": "BUY", "transaction_date": purchase_date,
                        "quantity": float(quantity), "price": float(purchase_price),
                        "brokerage": float(brokerage), "other_charges": float(other_charges),
                    })
                    st.success(f"Virtual purchase saved locally: {quantity:g} × {symbol} for ₹{total:,.2f}")

    with sell_tab:
        positions = virtual_positions
        if not (stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id")):
            qty_by_symbol = {}
            cost_by_symbol = {}
            for tx in st.session_state.virtual_transactions:
                key = (tx["stock_symbol"], tx["exchange"])
                if tx["transaction_type"] == "BUY":
                    gross = tx["quantity"] * tx["price"] + tx["brokerage"] + tx["other_charges"]
                    qty_by_symbol[key] = qty_by_symbol.get(key, 0) + tx["quantity"]
                    cost_by_symbol[key] = cost_by_symbol.get(key, 0) + gross
                else:
                    key_qty = qty_by_symbol.get(key, 0)
                    key_cost = cost_by_symbol.get(key, 0)
                    sell_qty = tx["quantity"]
                    allocated = key_cost * (sell_qty / key_qty) if key_qty else 0
                    qty_by_symbol[key] = key_qty - sell_qty
                    cost_by_symbol[key] = key_cost - allocated
            positions = [
                {"symbol": key[0], "stock_name": key[0], "exchange": key[1],
                 "remaining_quantity": qty, "cost_basis": cost_by_symbol[key]}
                for key, qty in qty_by_symbol.items() if qty > 1e-9
            ]

        if positions:
            with st.form("virtual_sell_form"):
                labels = [f'{p["symbol"]} · {p["remaining_quantity"]:g} shares · {p["exchange"]}' for p in positions]
                selected = st.selectbox("Active virtual holding", labels)
                index = labels.index(selected)
                position = positions[index]
                c1, c2 = st.columns(2)
                sell_date = c1.date_input("Selling date", value=datetime.now(IST).date())
                sell_price = c2.number_input("Selling price (₹)", min_value=0.01, value=100.0, step=1.0)
                c3, c4 = st.columns(2)
                sell_qty = c3.number_input("Quantity to sell", min_value=0.0001, max_value=float(position["remaining_quantity"]), value=float(position["remaining_quantity"]), step=1.0)
                sell_charges = c4.number_input("Selling charges (₹)", min_value=0.0, value=0.0, step=10.0)
                sell_other_charges = st.number_input("Other selling charges (₹)", min_value=0.0, value=0.0, step=10.0)
                sell_notes = st.text_input("Sell notes")
                confirm_sell = st.form_submit_button("Confirm Virtual Sell", type="primary", width="stretch")

            if confirm_sell:
                if stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id"):
                    try:
                        stockagent_db.virtual_sell(
                            st.session_state["user_id"], position["symbol"], position["exchange"],
                            sell_date, float(sell_qty), float(sell_price),
                            float(sell_charges), float(sell_other_charges), sell_notes,
                        )
                        st.success(f"Virtual sale saved: {sell_qty:g} × {position['symbol']}")
                    except ValueError as exc:
                        st.error(f"Virtual sale failed: {exc}")
                    except Exception:
                        logging.exception("Virtual sale could not be saved")
                        st.error("Virtual sale could not be saved. Please try again later.")
                else:
                    st.session_state.virtual_transactions.append({
                        "stock_symbol": position["symbol"], "stock_name": position["stock_name"],
                        "exchange": position["exchange"], "transaction_type": "SELL",
                        "transaction_date": sell_date, "quantity": float(sell_qty),
                        "price": float(sell_price), "brokerage": float(sell_charges),
                        "other_charges": float(sell_other_charges),
                    })
                    st.success(f"Virtual sale saved locally: {sell_qty:g} × {position['symbol']}")
        else:
            st.info("No active virtual holdings available to sell.")

    with holdings_tab:
        positions = virtual_positions
        if not (stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id")):
            qty_by_symbol = {}
            cost_by_symbol = {}
            for tx in st.session_state.virtual_transactions:
                key = (tx["stock_symbol"], tx["exchange"])
                if tx["transaction_type"] == "BUY":
                    qty_by_symbol[key] = qty_by_symbol.get(key, 0) + tx["quantity"]
                    cost_by_symbol[key] = cost_by_symbol.get(key, 0) + (
                        tx["quantity"] * tx["price"] + tx["brokerage"] + tx["other_charges"]
                    )
                else:
                    old_qty = qty_by_symbol.get(key, 0)
                    old_cost = cost_by_symbol.get(key, 0)
                    sell_qty = tx["quantity"]
                    allocated = old_cost * (sell_qty / old_qty) if old_qty else 0
                    qty_by_symbol[key] = max(0, old_qty - sell_qty)
                    cost_by_symbol[key] = max(0, old_cost - allocated)
            positions = [
                {"symbol": key[0], "stock_name": key[0], "exchange": key[1],
                 "remaining_quantity": qty, "cost_basis": cost_by_symbol[key]}
                for key, qty in qty_by_symbol.items() if qty > 1e-9
            ]
        if positions:
            rows = []
            for position in positions:
                current = live_prices((position["symbol"],)).get(position["symbol"])
                qty = position["remaining_quantity"]
                cost = position["cost_basis"]
                avg = cost / qty if qty else 0
                ltp = float(current) if current is not None else avg
                value = qty * ltp
                pnl = value - cost
                rows.append({"Symbol": position["symbol"], "Quantity": qty, "Average price": avg,
                             "Current price": ltp, "Invested": cost, "Current value": value,
                             "Unrealized P&L": pnl, "Return %": pnl / cost * 100 if cost else 0,
                             "Exchange": position["exchange"]})
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", alt="Active virtual portfolio holdings")
        else:
            st.info("No active virtual holdings yet. Use the Buy tab to create a paper position.")

    with history_tab:
        transactions = virtual_transactions
        if not (stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id")):
            transactions = st.session_state.virtual_transactions
        if transactions:
            st.dataframe(pd.DataFrame(transactions), hide_index=True, width="stretch", alt="Virtual transaction history")
        else:
            st.info("No virtual buy or sell transactions have been recorded.")
