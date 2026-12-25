import hashlib
import logging
import os
import uuid

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from ui.auth import render_authentication
from ui.constants import IST
from ui.dashboard_page import render_dashboard
from ui.data import live_prices
from ui.layout import render_shell
from ui.market_intelligence import render_market_intelligence
from ui.portfolio import render_portfolio_imports
from ui.session import (
    apply_authenticated_profile,
    clear_auth_session_state,
    client_user_agent,
    queue_clear_session_cookie,
    queue_set_session_cookie,
    read_session_cookie,
)
from ui.virtual_portfolio import render_virtual_portfolio


load_dotenv()

_VALID_NAV_ROUTES = {
    "Dashboard",
    "My Portfolio",
    "Virtual Portfolio",
    "Market Intelligence",
    "Watchlist",
    "Settings",
}
st.session_state.setdefault("active_nav", "Dashboard")
if st.session_state["active_nav"] in {"Stocks", "ETFs"}:
    st.session_state["active_nav"] = "Market Intelligence"
elif st.session_state["active_nav"] == "Mutual Funds":
    st.session_state["active_nav"] = "My Portfolio"
elif st.session_state["active_nav"] not in _VALID_NAV_ROUTES:
    st.session_state["active_nav"] = "Dashboard"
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


@st.cache_resource
def _ensure_database_initialized(_db_url_digest: str) -> bool:
    import database as real_db

    real_db.init_database()
    return True


def _format_ist_timestamp(value) -> str:
    if value is None or pd.isna(value):
        return ""
    timestamp = pd.Timestamp(value)
    if timestamp.tzinfo is None:
        timestamp = timestamp.tz_localize("UTC")
    return f"{timestamp.tz_convert(IST):%d %b %Y, %I:%M %p IST}"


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

    db_url = stockagent_db.database_url()
    if db_url:
        if getattr(stockagent_db, "__file__", None):
            _ensure_database_initialized(
                hashlib.sha256(db_url.encode("utf-8")).hexdigest()
            )
        else:
            stockagent_db.init_database()
        st.session_state["database_status"] = "PostgreSQL ready"
    else:
        st.session_state["database_status"] = "PostgreSQL not configured"
except Exception:
    logging.exception("StockAgent PostgreSQL initialization failed")
    stockagent_db = None
    st.session_state["database_status"] = "Database unavailable"


db_ready = bool(stockagent_db and stockagent_db.database_url())
user_id = st.session_state.get("user_id")
try:
    uuid.UUID(str(user_id))
except (ValueError, TypeError, AttributeError):
    st.session_state.pop("user_id", None)
    st.session_state.pop("username", None)
    st.session_state.pop("full_name", None)
    st.session_state.pop("risk_profile", None)
    user_id = None

session_transient_warning = None

# 1. Restore persistent server-side session from browser cookie after refresh / new tab
if not user_id and db_ready and hasattr(stockagent_db, "validate_user_session"):
    cookie_token = read_session_cookie()
    if cookie_token:
        try:
            session_info = stockagent_db.validate_user_session(cookie_token)
            if session_info:
                active_token = cookie_token
                active_session_id = session_info["session_id"]
                active_expires_at = session_info["expires_at"]
                if session_info.get("should_rotate") and hasattr(stockagent_db, "rotate_user_session"):
                    rotated = stockagent_db.rotate_user_session(cookie_token, client_user_agent())
                    if rotated:
                        active_token = rotated["token"]
                        active_session_id = rotated["session_id"]
                        active_expires_at = rotated["expires_at"]
                        queue_set_session_cookie(active_token, rotated["max_age_seconds"])
                st.session_state["_sa_session_token"] = active_token
                apply_authenticated_profile(
                    session_info["user_id"],
                    session_info["profile"],
                    session_id=active_session_id,
                    expires_at=active_expires_at,
                )
                user_id = session_info["user_id"]
            else:
                # Server explicitly confirmed token is expired or revoked
                queue_clear_session_cookie()
                if st.session_state.pop("_sa_just_logged_out", False):
                    st.session_state["auth_notice"] = "You have been signed out safely."
                else:
                    st.session_state["auth_notice"] = "Your session expired or was signed out. Please sign in again."
        except Exception:
            # Temporary DB/network hiccup: preserve cookie so the next refresh can restore it
            logging.warning("Transient error validating persistent session cookie.")
            st.session_state["auth_transient_error"] = (
                "Temporary database connection issue while restoring your session. "
                "Your sign-in cookie was kept — please reload in a moment."
            )

# 2. Verify active in-memory session against server without force-logging out on transient errors
elif user_id:
    if not db_ready:
        # Fail closed when database is completely unconfigured
        if st.session_state.get("database_status") == "PostgreSQL not configured":
            clear_auth_session_state()
            user_id = None
        else:
            session_transient_warning = (
                "Temporary database connection issue. Keeping your current session active "
                "until PostgreSQL reconnects; writes are paused until then."
            )
    else:
        session_token = st.session_state.get("_sa_session_token")
        if session_token and hasattr(stockagent_db, "validate_user_session"):
            try:
                session_info = stockagent_db.validate_user_session(session_token)
                if session_info and session_info["user_id"] == str(user_id):
                    apply_authenticated_profile(
                        session_info["user_id"],
                        session_info["profile"],
                        session_id=session_info["session_id"],
                        expires_at=session_info["expires_at"],
                    )
                    if session_info.get("should_rotate") and hasattr(stockagent_db, "rotate_user_session"):
                        rotated = stockagent_db.rotate_user_session(session_token, client_user_agent())
                        if rotated:
                            queue_set_session_cookie(rotated["token"], rotated["max_age_seconds"])
                            st.session_state["session_id"] = rotated["session_id"]
                            st.session_state["session_expires_at"] = rotated["expires_at"]
                else:
                    clear_auth_session_state()
                    queue_clear_session_cookie()
                    st.session_state["auth_notice"] = "Your session expired or was revoked. Please sign in again."
                    user_id = None
            except Exception:
                # Transient network/DB error: keep existing authenticated session
                logging.warning("Transient error re-validating active StockAgent session.")
                session_transient_warning = (
                    "Temporary connection issue verifying your session — you remain signed in."
                )
        else:
            try:
                profile = stockagent_db.get_user_profile(user_id)
                if profile:
                    apply_authenticated_profile(user_id, profile)
                else:
                    clear_auth_session_state()
                    user_id = None
            except Exception:
                # Preserve session on transient DB hiccup when profile was previously verified
                logging.warning("Transient error loading active user profile.")
                if st.session_state.get("username"):
                    session_transient_warning = (
                        "Temporary connection issue refreshing your profile — you remain signed in."
                    )
                else:
                    clear_auth_session_state()
                    user_id = None

if not user_id:
    render_authentication(stockagent_db)
    st.stop()

if "database_status" not in st.session_state:
    st.session_state["database_status"] = "PostgreSQL ready"

category = render_shell(stockagent_db)
if session_transient_warning:
    st.warning(session_transient_warning, icon=":material/wifi_off:")

if category == "Dashboard":
    render_dashboard(stockagent_db)
elif category == "Watchlist":
    st.subheader("My watchlist", divider="blue")
    watchlist_notice = st.session_state.pop("watchlist_notice", None)
    if watchlist_notice:
        st.success(watchlist_notice)
    if stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id"):
        current_user_id = st.session_state["user_id"]
        with st.expander("Add or update watchlist symbol", False):
            with st.form("watchlist_add_form", clear_on_submit=True):
                w1, w2, w3 = st.columns([2, 1.2, 1.3])
                wl_symbol = w1.text_input("Symbol", placeholder="TCS").strip().upper()
                wl_type = w2.selectbox("Asset type", ["STOCK", "ETF", "MUTUAL_FUND"])
                wl_target = w3.number_input(
                    "Target buy price (optional)",
                    min_value=0.0,
                    value=0.0,
                    step=10.0,
                )
                wl_notes = st.text_input("Notes (optional)", placeholder="Entry thesis or alert level")
                wl_submit = st.form_submit_button("Save to watchlist", type="primary")
            if wl_submit:
                try:
                    stockagent_db.add_watchlist_item(
                        current_user_id,
                        wl_symbol,
                        wl_symbol,
                        wl_type,
                        wl_notes,
                        float(wl_target) if wl_target > 0 else None,
                    )
                    st.session_state["watchlist_notice"] = f"{wl_symbol} saved to your watchlist."
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
                except Exception:
                    logging.exception("Could not save watchlist item")
                    st.error("Could not save watchlist item. Please try again.")

        try:
            items = stockagent_db.get_watchlist(current_user_id)
            if items:
                quote_symbols = tuple(sorted({
                    item["symbol"] for item in items if item.get("asset_type") in ("STOCK", "ETF")
                }))
                price_map = {}
                if quote_symbols:
                    try:
                        fetched = live_prices(quote_symbols)
                        price_map = {
                            str(sym).upper(): round(float(val), 2)
                            for sym, val in fetched.items()
                            if pd.notna(val) and float(val) > 0
                        }
                    except Exception:
                        logging.warning("Live prices unavailable for watchlist.")
                rows = [
                    {
                        "Symbol": item["symbol"],
                        "Type": item["asset_type"],
                        "Current price": price_map.get(str(item["symbol"]).upper()),
                        "Target buy price": item["target_buy_price"],
                        "Notes": item.get("notes") or "",
                        "Added (IST)": _format_ist_timestamp(item.get("added_at")),
                    }
                    for item in items
                ]
                st.dataframe(
                    pd.DataFrame(rows),
                    hide_index=True,
                    width="stretch",
                    alt="Saved watchlist",
                )
                r1, r2 = st.columns([3, 1], vertical_alignment="bottom")
                remove_symbol = r1.selectbox(
                    "Remove symbol from watchlist",
                    [item["symbol"] for item in items],
                    key="watchlist_remove_symbol",
                )
                if r2.button("Remove", key="watchlist_remove_button", width="stretch"):
                    try:
                        stockagent_db.remove_watchlist_item(current_user_id, remove_symbol)
                        st.session_state["watchlist_notice"] = f"{remove_symbol} removed from your watchlist."
                        st.rerun()
                    except Exception:
                        logging.exception("Could not remove watchlist item")
                        st.error("Could not remove watchlist item. Please try again.")
            else:
                st.info("No saved watchlist items yet.")
        except Exception:
            logging.exception("Could not load the user watchlist")
            st.warning("Your watchlist could not be loaded. Please try again later.")
    else:
        st.info("Configure DATABASE_URL to persist and isolate watchlists by user.")

elif category == "Settings":
    st.subheader("Settings", divider="blue")
    settings_notice = st.session_state.pop("settings_notice", None)
    if settings_notice:
        st.success(settings_notice)
    risk_options = ["CONSERVATIVE", "MODERATE", "AGGRESSIVE"]
    current_risk = st.session_state.get("risk_profile", "MODERATE")
    risk_index = risk_options.index(current_risk) if current_risk in risk_options else 1
    with st.form("settings_profile_form"):
        c1, c2 = st.columns(2)
        updated_name = c1.text_input(
            "Full name",
            value=st.session_state.get("full_name", ""),
            max_chars=150,
        )
        updated_risk = c2.selectbox("Risk profile", risk_options, index=risk_index)
        save_settings = st.form_submit_button("Save profile settings", type="primary")
    if save_settings:
        if not (stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id")):
            st.error("PostgreSQL is required to save profile settings.")
        else:
            try:
                saved = stockagent_db.update_user_profile(
                    st.session_state["user_id"], updated_name, updated_risk
                )
                st.session_state["full_name"] = saved["full_name"]
                st.session_state["risk_profile"] = saved["risk_profile"]
                st.session_state["settings_notice"] = "Profile settings saved."
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
            except Exception:
                logging.exception("Could not save profile settings")
                st.error("Profile settings could not be saved. Please try again.")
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
