import logging
from datetime import datetime, timezone

from html import escape

import pandas as pd
import streamlit as st

from market_data import enrich_stock_recommendations
from .constants import IST
from .data import (
    analyse,
    cached_prices_by_exchange,
    fresh_prices_by_exchange,
    live_price_for_exchange,
)


def _format_ist_timestamp(value) -> str:
    if value is None or pd.isna(value):
        return ""
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is None:
        timestamp = timestamp.tz_localize("UTC")
    return f"{timestamp.tz_convert(IST):%d %b %Y, %I:%M %p IST}"


def _position_key(position: dict) -> tuple[str, str]:
    symbol = str(position.get("symbol") or position.get("stock_symbol") or "").strip().upper()
    exchange = "BSE" if str(position.get("exchange") or "NSE").strip().upper() == "BSE" else "NSE"
    return symbol, exchange


def _fetch_batched_prices(positions) -> dict[tuple[str, str], float]:
    unique_pairs = tuple(sorted({_position_key(p) for p in positions if p.get("symbol") or p.get("stock_symbol")}))
    if not unique_pairs:
        return {}
    try:
        raw_map = cached_prices_by_exchange(unique_pairs)
        return {
            (str(sym).upper(), str(ex).upper()): float(val)
            for (sym, ex), val in raw_map.items()
            if pd.notna(val) and float(val) > 0
        }
    except Exception:
        logging.warning("Latest prices unavailable for virtual portfolio.")
        return {}


def _positions_from_local_transactions(transactions: list[dict]) -> list[dict]:
    qty_by_symbol: dict[tuple[str, str], float] = {}
    cost_by_symbol: dict[tuple[str, str], float] = {}
    for tx in transactions:
        symbol = tx.get("symbol") or tx.get("stock_symbol", "")
        key = (symbol, tx["exchange"])
        if tx["transaction_type"] == "BUY":
            qty_by_symbol[key] = qty_by_symbol.get(key, 0.0) + float(tx["quantity"])
            cost_by_symbol[key] = cost_by_symbol.get(key, 0.0) + (
                float(tx["quantity"]) * float(tx["price"])
                + float(tx["brokerage"]) + float(tx["other_charges"])
            )
        else:
            old_qty = qty_by_symbol.get(key, 0.0)
            old_cost = cost_by_symbol.get(key, 0.0)
            sell_qty = float(tx["quantity"])
            allocated = old_cost * (sell_qty / old_qty) if old_qty else 0.0
            qty_by_symbol[key] = max(0.0, old_qty - sell_qty)
            cost_by_symbol[key] = max(0.0, old_cost - allocated)
    return [
        {
            "symbol": key[0],
            "stock_name": key[0],
            "exchange": key[1],
            "remaining_quantity": qty,
            "cost_basis": cost_by_symbol[key],
        }
        for key, qty in qty_by_symbol.items()
        if qty > 1e-9
    ]


def render_virtual_portfolio(stockagent_db) -> None:
    st.subheader("Virtual Portfolio", divider="blue")
    st.caption("Paper trading only — virtual transactions never place Groww or brokerage orders.")

    trade_notice = st.session_state.pop("virtual_trade_notice", None)
    if trade_notice:
        st.success(trade_notice)

    price_notice = st.session_state.pop("virtual_price_notice", None)
    if price_notice:
        level, msg = price_notice
        if level == "warning":
            st.warning(msg)
        else:
            st.success(msg)

    last_auto_analysis = st.session_state.get("virtual_last_auto_analysis")
    if last_auto_analysis:
        st.markdown(
            f"""
            <div class="ai-signal-card" style="margin-bottom:14px">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
                <div style="font-size:15px;font-weight:800;color:#0f172a">⚡ Last auto paper buy: {escape(str(last_auto_analysis['symbol']))} ({escape(str(last_auto_analysis['exchange']))})</div>
                <span class="tag-buy">{escape(str(last_auto_analysis.get('signal', 'Paper fill')))} · {float(last_auto_analysis.get('confidence_pct', 0)):.0f}%</span>
              </div>
              <div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:8px;font-size:12px">
                <div><div style="color:#64748b">Executed price</div><div style="font-weight:700;color:#0f172a">₹{float(last_auto_analysis['price']):,.2f}</div></div>
                <div><div style="color:#64748b">Target</div><div style="font-weight:700;color:#15803d">{f"₹{float(last_auto_analysis['target_price']):,.2f}" if last_auto_analysis.get('target_price') else "N/A"}</div></div>
                <div><div style="color:#64748b">Stop loss</div><div style="font-weight:700;color:#b91c1c">{f"₹{float(last_auto_analysis['stop_loss']):,.2f}" if last_auto_analysis.get('stop_loss') else "N/A"}</div></div>
                <div><div style="color:#64748b">Hold period</div><div style="font-weight:700;color:#0284c7">{escape(str(last_auto_analysis.get('hold_days', 'N/A')))}</div></div>
              </div>
              <div style="font-size:12px;color:#334155;margin-top:6px"><b>Analysis:</b> {escape(str(last_auto_analysis.get('why_choose', 'Executed at live fetched price.')))}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if "virtual_transactions" not in st.session_state:
        st.session_state.virtual_transactions = []

    use_database = bool(stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id"))
    virtual_positions = []
    virtual_transactions = []
    if use_database:
        try:
            virtual_positions = stockagent_db.get_virtual_positions(st.session_state["user_id"])
            virtual_transactions = stockagent_db.get_virtual_transactions(st.session_state["user_id"])
        except Exception:
            logging.exception("Could not load the virtual portfolio")
            st.error("The virtual portfolio could not be loaded. Please try again later.")
            st.stop()
    else:
        virtual_transactions = st.session_state.virtual_transactions
        virtual_positions = _positions_from_local_transactions(virtual_transactions)

    quote_map = _fetch_batched_prices(virtual_positions)
    fresh_quotes = st.session_state.get("virtual_fresh_quotes") or {}
    if fresh_quotes:
        quote_map.update({
            (str(sym).upper(), str(ex).upper()): float(val)
            for (sym, ex), val in fresh_quotes.items()
            if pd.notna(val) and float(val) > 0
        })

    invested = sum(float(p["cost_basis"]) for p in virtual_positions)
    current_value = 0.0
    unrealized_pnl = 0.0
    for p in virtual_positions:
        qty = float(p["remaining_quantity"])
        cost = float(p["cost_basis"])
        ltp = quote_map.get(_position_key(p))
        value = qty * float(ltp) if ltp is not None else cost
        current_value += value
        unrealized_pnl += value - cost
    realized_pnl = sum(
        float(tx["realized_pnl"])
        for tx in virtual_transactions
        if tx.get("realized_pnl") is not None
    )
    total_pnl = realized_pnl + unrealized_pnl
    return_pct = total_pnl / invested * 100 if invested else 0.0

    is_empty = (not virtual_positions) and (not virtual_transactions)

    if is_empty:
        st.markdown(
            """
            <div class="sa-empty-state">
              <div class="sa-empty-icon">🧪</div>
              <div class="sa-empty-title">Start Fresh — No Virtual Trades Yet</div>
              <div class="sa-empty-desc">
                Your paper-trading history is completely clear. Pick any NSE or BSE stock below to
                simulate trades at the live fetched price — zero impact on your real Groww holdings.
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        refreshed_at_utc = st.session_state.get("virtual_fresh_quotes_at")
        refreshed_label = (
            f" · Last refreshed {_format_ist_timestamp(refreshed_at_utc)}"
            if refreshed_at_utc
            else " · Auto-cached 2 min"
        )
        hdr_col1, hdr_col2, hdr_col3 = st.columns([2.4, 1.15, 1.25], vertical_alignment="center")
        with hdr_col1:
            st.caption(f"Yahoo Finance NSE/BSE quotes (may be delayed){refreshed_label}")
        with hdr_col2:
            if st.button(
                "🔄 Refresh prices",
                key="virtual_refresh_prices",
                type="primary",
                width="stretch",
                disabled=not virtual_positions,
            ):
                pairs = tuple(sorted({_position_key(p) for p in virtual_positions}))
                with st.spinner(f"Fetching fresh NSE/BSE prices for {len(pairs)} virtual position(s)..."):
                    try:
                        fetched = fresh_prices_by_exchange(pairs)
                    except Exception:
                        logging.exception("Virtual portfolio price refresh failed")
                        fetched = {}
                st.session_state["virtual_fresh_quotes"] = fetched
                now_utc = datetime.now(timezone.utc)
                st.session_state["virtual_fresh_quotes_at"] = now_utc.isoformat()
                if fetched and len(fetched) == len(pairs):
                    st.session_state["virtual_price_notice"] = (
                        "success",
                        f"Refreshed prices for all {len(fetched)}/{len(pairs)} virtual position(s) "
                        f"at {_format_ist_timestamp(now_utc)}.",
                    )
                elif fetched:
                    missing = [f"{s} ({e})" for s, e in pairs if (s, e) not in fetched]
                    st.session_state["virtual_price_notice"] = (
                        "warning",
                        f"Refreshed {len(fetched)}/{len(pairs)} position(s). Unavailable: {', '.join(missing)}.",
                    )
                else:
                    st.session_state["virtual_price_notice"] = (
                        "warning",
                        "Could not fetch updated quotes from Yahoo Finance right now. Falling back to last available / cost price.",
                    )
                st.rerun()
        with hdr_col3:
            with st.popover("🗑️ Clear virtual history", width="stretch"):
                st.write(
                    "This permanently deletes all your **virtual** positions and transactions. "
                    "Real Groww holdings, market data, and mutual fund records are never affected."
                )
                confirm_clear = st.checkbox(
                    "Yes, clear all virtual history",
                    key="confirm_clear_virtual_history",
                )
                if st.button(
                    "Delete virtual history",
                    key="clear_virtual_history_btn",
                    type="primary",
                    disabled=not confirm_clear,
                    width="stretch",
                ):
                    if use_database:
                        try:
                            deleted = stockagent_db.clear_virtual_portfolio(st.session_state["user_id"])
                            st.session_state.virtual_transactions = []
                            st.session_state.pop("virtual_last_auto_analysis", None)
                            st.session_state.pop("virtual_fresh_quotes", None)
                            st.session_state.pop("virtual_fresh_quotes_at", None)
                            st.session_state["virtual_trade_notice"] = (
                                f"Virtual history cleared ({deleted.get('transactions_deleted', 0)} transaction(s), "
                                f"{deleted.get('positions_deleted', 0)} position(s) removed)."
                            )
                            st.rerun()
                        except Exception:
                            logging.exception("Could not clear virtual portfolio history")
                            st.error("Could not clear virtual history. Please try again later.")
                    else:
                        st.session_state.virtual_transactions = []
                        st.session_state.pop("virtual_last_auto_analysis", None)
                        st.session_state.pop("virtual_fresh_quotes", None)
                        st.session_state.pop("virtual_fresh_quotes_at", None)
                        st.session_state["virtual_trade_notice"] = "Local virtual history cleared."
                        st.rerun()

        a1, a2, a3, a4 = st.columns(4)
        a1.metric("Virtual investment", f"₹{invested:,.0f}", border=True)
        a2.metric("Current value", f"₹{current_value:,.0f}", border=True)
        a3.metric("Realized P&L", f"₹{realized_pnl:,.0f}", border=True)
        a4.metric("Unrealized P&L", f"₹{unrealized_pnl:,.0f}", border=True)
        b1, b2, b3, b4 = st.columns(4)
        b1.metric("Total P&L", f"₹{total_pnl:,.0f}", f"{return_pct:.2f}%", border=True)
        b2.metric("Active positions", len(virtual_positions), border=True)
        closed_positions = len({
            (tx.get("symbol") or tx.get("stock_symbol", ""), tx["exchange"])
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
            parsed_dates = pd.to_datetime(transaction_frame["transaction_date"], errors="coerce")
            if getattr(parsed_dates.dt, "tz", None) is not None:
                parsed_dates = parsed_dates.dt.tz_convert("UTC").dt.tz_localize(None)
            transaction_frame["transaction_date"] = parsed_dates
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
                    st.line_chart(chart_frame, height=220, width="stretch", alt="Cumulative realized virtual P&L")

    buy_tab, sell_tab, holdings_tab, history_tab = st.tabs(["Buy", "Sell", "Holdings", "Transaction history"])

    with buy_tab:
        st.markdown("#### ⚡ Auto-analyze & buy at live market price")
        st.caption(
            "Enter a stock symbol and number of shares. StockAgent fetches the latest live "
            "market price, runs multi-factor analysis, and records a **paper-only** purchase "
            "automatically (never places a real brokerage order)."
        )
        with st.form("virtual_auto_buy_form"):
            ac1, ac2, ac3 = st.columns([2, 1.1, 1.2])
            auto_symbol = ac1.text_input(
                "Stock symbol", placeholder="TCS", key="auto_buy_symbol"
            ).strip().upper()
            auto_exchange = ac2.segmented_control(
                "Exchange", ["NSE", "BSE"], default="NSE", key="auto_buy_exchange"
            )
            auto_qty = ac3.number_input(
                "Number of shares",
                min_value=1,
                value=1,
                step=1,
                key="auto_buy_quantity",
            )
            auto_notes = st.text_input(
                "Notes (optional)",
                placeholder="Auto paper entry at current market price",
                key="auto_buy_notes",
            )
            auto_submit = st.form_submit_button(
                "Analyze live price & auto-buy (paper)",
                type="primary",
                width="stretch",
            )

        if auto_submit:
            if not auto_symbol:
                st.error("Enter a stock symbol.")
            elif auto_exchange not in ("NSE", "BSE"):
                st.error("Select an exchange (NSE or BSE).")
            else:
                with st.spinner(f"Fetching live {auto_exchange} price and analyzing {auto_symbol}..."):
                    fetched_price = live_price_for_exchange(auto_symbol, auto_exchange)
                    analysis_info: dict = {}
                    if auto_exchange == "NSE":
                        try:
                            raw_analysis = analyse((auto_symbol,))
                            enriched = enrich_stock_recommendations(raw_analysis)
                            if not enriched.empty:
                                analysis_info = enriched.iloc[0].to_dict()
                        except Exception:
                            logging.warning("Multi-factor analysis unavailable during auto paper buy.")
                if fetched_price is None or fetched_price <= 0:
                    st.error(
                        f"Could not fetch a live price for {auto_symbol} ({auto_exchange}). "
                        "No paper trade was recorded."
                    )
                else:
                    qty_val = float(auto_qty)
                    total_cost = qty_val * fetched_price
                    today_ist = datetime.now(IST).date()
                    signal_text = str(analysis_info.get("signal", "Paper fill"))
                    conf_val = float(analysis_info.get("confidence_pct", 0.0))
                    hold_text = str(analysis_info.get("hold_days", "Not analyzed"))
                    why_text = str(
                        analysis_info.get(
                            "why_choose",
                            "Purchased at latest live fetched market price (technical history unavailable).",
                        )
                    )
                    combined_note = (
                        f"{auto_notes.strip()} | " if auto_notes.strip() else ""
                    ) + f"Auto paper buy @ ₹{fetched_price:,.2f} ({signal_text}, {conf_val:.0f}%)"
                    summary_payload = {
                        "symbol": auto_symbol,
                        "exchange": auto_exchange,
                        "price": fetched_price,
                        "signal": signal_text,
                        "confidence_pct": conf_val,
                        "target_price": analysis_info.get("target_price"),
                        "stop_loss": analysis_info.get("stop_loss"),
                        "hold_days": hold_text,
                        "why_choose": why_text,
                    }
                    if use_database:
                        try:
                            stockagent_db.virtual_buy(
                                st.session_state["user_id"],
                                auto_symbol,
                                auto_symbol,
                                auto_exchange,
                                today_ist,
                                qty_val,
                                fetched_price,
                                0.0,
                                0.0,
                                combined_note[:2000],
                            )
                            st.session_state["virtual_last_auto_analysis"] = summary_payload
                            st.session_state["virtual_trade_notice"] = (
                                f"Auto paper purchase executed: {qty_val:g} × {auto_symbol} "
                                f"@ ₹{fetched_price:,.2f} (total ₹{total_cost:,.2f})."
                            )
                            st.rerun()
                        except ValueError as exc:
                            st.error(f"Auto paper purchase failed: {exc}")
                        except Exception:
                            logging.exception("Auto virtual purchase could not be saved")
                            st.error("Auto paper purchase could not be saved. Please try again later.")
                    else:
                        st.session_state.virtual_transactions.append({
                            "symbol": auto_symbol, "stock_name": auto_symbol, "exchange": auto_exchange,
                            "transaction_type": "BUY", "transaction_date": today_ist,
                            "quantity": qty_val, "price": fetched_price,
                            "brokerage": 0.0, "other_charges": 0.0,
                            "notes": combined_note[:2000], "allocated_cost_basis": None, "realized_pnl": None,
                        })
                        st.session_state["virtual_last_auto_analysis"] = summary_payload
                        st.session_state["virtual_trade_notice"] = (
                            f"Auto paper purchase saved locally: {qty_val:g} × {auto_symbol} "
                            f"@ ₹{fetched_price:,.2f} (total ₹{total_cost:,.2f})."
                        )
                        st.rerun()

        with st.expander("Manual buy entry (custom price or date)", False):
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
                confirm = st.form_submit_button("Confirm Virtual Purchase", type="secondary", width="stretch")

            if confirm:
                if not symbol:
                    st.error("Enter a stock symbol.")
                elif exchange not in ("NSE", "BSE"):
                    st.error("Select an exchange (NSE or BSE).")
                else:
                    gross = float(quantity) * float(purchase_price)
                    total = gross + float(brokerage) + float(other_charges)
                    if use_database:
                        try:
                            stockagent_db.virtual_buy(
                                st.session_state["user_id"], symbol, symbol, exchange,
                                purchase_date, float(quantity), float(purchase_price),
                                float(brokerage), float(other_charges), notes,
                            )
                            st.session_state["virtual_trade_notice"] = (
                                f"Virtual purchase saved: {quantity:g} × {symbol} for ₹{total:,.2f}"
                            )
                            st.rerun()
                        except ValueError as exc:
                            st.error(f"Virtual purchase failed: {exc}")
                        except Exception:
                            logging.exception("Virtual purchase could not be saved")
                            st.error("Virtual purchase could not be saved. Please try again later.")
                    else:
                        st.session_state.virtual_transactions.append({
                            "symbol": symbol, "stock_name": symbol, "exchange": exchange,
                            "transaction_type": "BUY", "transaction_date": purchase_date,
                            "quantity": float(quantity), "price": float(purchase_price),
                            "brokerage": float(brokerage), "other_charges": float(other_charges),
                            "notes": notes or None, "allocated_cost_basis": None, "realized_pnl": None,
                        })
                        st.session_state["virtual_trade_notice"] = (
                            f"Virtual purchase saved locally: {quantity:g} × {symbol} for ₹{total:,.2f}"
                        )
                        st.rerun()

    with sell_tab:
        if virtual_positions:
            labels = [
                f'{p["symbol"]} · {p["remaining_quantity"]:g} shares · {p["exchange"]}'
                for p in virtual_positions
            ]
            selected = st.selectbox("Active virtual holding", labels, key="virtual_sell_selection")
            index = labels.index(selected)
            position = virtual_positions[index]
            avg_cost = (
                float(position["cost_basis"]) / float(position["remaining_quantity"])
                if float(position["remaining_quantity"]) else 100.0
            )
            default_sell_price = max(
                0.01,
                float(quote_map.get(_position_key(position), avg_cost)),
            )
            with st.form("virtual_sell_form"):
                c1, c2 = st.columns(2)
                sell_date = c1.date_input("Selling date", value=datetime.now(IST).date())
                sell_price = c2.number_input(
                    "Selling price (₹)",
                    min_value=0.01,
                    value=round(default_sell_price, 2),
                    step=1.0,
                )
                c3, c4 = st.columns(2)
                sell_qty = c3.number_input(
                    "Quantity to sell",
                    min_value=0.0001,
                    max_value=float(position["remaining_quantity"]),
                    value=float(position["remaining_quantity"]),
                    step=1.0,
                )
                sell_charges = c4.number_input("Selling charges (₹)", min_value=0.0, value=0.0, step=10.0)
                sell_other_charges = st.number_input("Other selling charges (₹)", min_value=0.0, value=0.0, step=10.0)
                sell_notes = st.text_input("Sell notes")
                confirm_sell = st.form_submit_button("Confirm Virtual Sell", type="primary", width="stretch")

            if confirm_sell:
                if use_database:
                    try:
                        stockagent_db.virtual_sell(
                            st.session_state["user_id"], position["symbol"], position["exchange"],
                            sell_date, float(sell_qty), float(sell_price),
                            float(sell_charges), float(sell_other_charges), sell_notes,
                        )
                        st.session_state["virtual_trade_notice"] = (
                            f"Virtual sale saved: {sell_qty:g} × {position['symbol']}"
                        )
                        st.rerun()
                    except ValueError as exc:
                        st.error(f"Virtual sale failed: {exc}")
                    except Exception:
                        logging.exception("Virtual sale could not be saved")
                        st.error("Virtual sale could not be saved. Please try again later.")
                else:
                    allocated_cost = avg_cost * float(sell_qty)
                    realized = float(sell_qty) * float(sell_price) - allocated_cost - float(sell_charges) - float(sell_other_charges)
                    st.session_state.virtual_transactions.append({
                        "symbol": position["symbol"], "stock_name": position["stock_name"],
                        "exchange": position["exchange"], "transaction_type": "SELL",
                        "transaction_date": sell_date, "quantity": float(sell_qty),
                        "price": float(sell_price), "brokerage": float(sell_charges),
                        "other_charges": float(sell_other_charges),
                        "notes": sell_notes or None,
                        "allocated_cost_basis": allocated_cost,
                        "realized_pnl": realized,
                    })
                    st.session_state["virtual_trade_notice"] = (
                        f"Virtual sale saved locally: {sell_qty:g} × {position['symbol']}"
                    )
                    st.rerun()
        else:
            st.info("No active virtual holdings available to sell.")

    with holdings_tab:
        if virtual_positions:
            rows = []
            for position in virtual_positions:
                current = quote_map.get(_position_key(position))
                qty = float(position["remaining_quantity"])
                cost = float(position["cost_basis"])
                avg = cost / qty if qty else 0.0
                ltp = float(current) if current is not None else avg
                value = qty * ltp
                pnl = value - cost
                rows.append({
                    "Symbol": position["symbol"],
                    "Quantity": qty,
                    "Average price": round(avg, 2),
                    "Current price": round(ltp, 2),
                    "Invested": round(cost, 2),
                    "Current value": round(value, 2),
                    "Unrealized P&L": round(pnl, 2),
                    "Return %": round(pnl / cost * 100, 2) if cost else 0.0,
                    "Exchange": position["exchange"],
                    "Price source": "Yahoo Finance" if current is not None else "Fallback (cost)",
                })
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", alt="Active virtual portfolio holdings")
        else:
            st.info("No active virtual holdings yet. Use the Buy tab to create a paper position.")

    with history_tab:
        if virtual_transactions:
            history_rows = []
            for tx in virtual_transactions:
                history_rows.append({
                    "Date": str(tx.get("transaction_date", "")),
                    "Type": tx.get("transaction_type", ""),
                    "Symbol": tx.get("symbol") or tx.get("stock_symbol", ""),
                    "Exchange": tx.get("exchange", ""),
                    "Quantity": round(float(tx.get("quantity", 0)), 4),
                    "Price": round(float(tx.get("price", 0)), 2),
                    "Brokerage": round(float(tx.get("brokerage", 0)), 2),
                    "Other charges": round(float(tx.get("other_charges", 0)), 2),
                    "Realized P&L": (
                        round(float(tx["realized_pnl"]), 2)
                        if tx.get("realized_pnl") is not None else None
                    ),
                    "Notes": tx.get("notes") or "",
                    "Recorded (IST)": _format_ist_timestamp(tx.get("created_at")),
                })
            st.dataframe(pd.DataFrame(history_rows), hide_index=True, width="stretch", alt="Virtual transaction history")
        else:
            st.info("No virtual buy or sell transactions have been recorded.")
