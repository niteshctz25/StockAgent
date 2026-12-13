import logging
import os
import uuid

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from ui.auth import render_authentication
from ui.dashboard_page import render_dashboard
from ui.data import live_prices
from ui.layout import render_shell
from ui.market_intelligence import render_market_intelligence
from ui.portfolio import render_portfolio_imports
from ui.virtual_portfolio import render_virtual_portfolio


load_dotenv()

st.session_state.setdefault("active_nav", "Dashboard")
if st.session_state["active_nav"] in {"Stocks", "ETFs"}:
    st.session_state["active_nav"] = "Market Intelligence"
elif st.session_state["active_nav"] == "Mutual Funds":
    st.session_state["active_nav"] = "My Portfolio"
st.set_page_config(
    page_title="StockAgent | Command Centre",
    page_icon=":material/query_stats:",
    layout="wide",
)


def secret(name, default=""):
    try:
        value = st.secrets.get(name)
        if value:
            return value
    except Exception:
        pass
    return os.getenv(name, default)


for database_setting in ("DATABASE_URL", "POSTGRES_URL"):
    if not os.getenv(database_setting):
        configured_value = secret(database_setting)
        if configured_value:
            os.environ[database_setting] = str(configured_value)

if not os.getenv("GEMINI_API_KEY"):
    configured_gemini_key = secret("GEMINI_API_KEY")
    if configured_gemini_key:
        os.environ["GEMINI_API_KEY"] = str(configured_gemini_key)

try:
    import database as stockagent_db

    if stockagent_db.database_url():
        stockagent_db.init_database()
        st.session_state["database_status"] = "PostgreSQL ready"
    else:
        st.session_state["database_status"] = "PostgreSQL not configured"
except Exception:
    logging.exception("StockAgent PostgreSQL initialization failed")
    stockagent_db = None
    st.session_state["database_status"] = "Database unavailable"


user_id = st.session_state.get("user_id")
try:
    uuid.UUID(str(user_id))
except (ValueError, TypeError, AttributeError):
    st.session_state.pop("user_id", None)
    st.session_state.pop("username", None)
    st.session_state.pop("full_name", None)
    user_id = None

if user_id:
    if not stockagent_db or not stockagent_db.database_url():
        st.session_state.pop("user_id", None)
        user_id = None
    else:
        try:
            profile = stockagent_db.get_user_profile(user_id)
            if profile:
                st.session_state["username"] = profile["username"]
                st.session_state["full_name"] = profile["full_name"]
            else:
                st.session_state.pop("user_id", None)
                st.session_state.pop("username", None)
                st.session_state.pop("full_name", None)
                user_id = None
        except Exception:
            logging.exception("Could not verify the active StockAgent session")
            st.session_state.pop("user_id", None)
            user_id = None

if not user_id:
    render_authentication(stockagent_db)
    st.stop()

if "database_status" not in st.session_state:
    st.session_state["database_status"] = "PostgreSQL ready"


category = render_shell()

if category == "Dashboard":
    render_dashboard(stockagent_db)
elif category == "Watchlist":
    st.subheader("My watchlist", divider="blue")
    if stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id"):
        try:
            items = stockagent_db.get_watchlist(st.session_state["user_id"])
            if items:
                rows = []
                for item in items:
                    live = live_prices((item["symbol"],)).get(item["symbol"])
                    rows.append({"Symbol": item["symbol"], "Type": item["asset_type"],
                                 "Current price": live if live is not None else None,
                                 "Target buy price": item["target_buy_price"],
                                 "Added": item["added_at"]})
                st.dataframe(
                    pd.DataFrame(rows),
                    hide_index=True,
                    width="stretch",
                    alt="Saved watchlist",
                )
            else:
                st.info("No saved watchlist items yet.")
        except Exception:
            logging.exception("Could not load the user watchlist")
            st.warning("Your watchlist could not be loaded. Please try again later.")
    else:
        st.info("Configure DATABASE_URL to persist and isolate watchlists by user.")

elif category == "Settings":
    st.subheader("Settings", divider="blue")
    c1, c2 = st.columns(2)
    c1.text_input("Full name", value=st.session_state.get("full_name", ""))
    c2.selectbox("Risk profile", ["CONSERVATIVE", "MODERATE", "AGGRESSIVE"], index=1)
    st.text_input(
        "Database status",
        value=st.session_state.get("database_status", "PostgreSQL not configured"),
        disabled=True,
    )
    st.caption(
        "Portfolio statements are stored per signed-in account. Keep AI API keys "
        "in private app secrets; this app does not accept Groww credentials."
    )

elif category == "My Portfolio":
    render_portfolio_imports(stockagent_db)
elif category == "Market Intelligence":
    render_market_intelligence(stockagent_db)
elif category == "Virtual Portfolio":
    render_virtual_portfolio(stockagent_db)
