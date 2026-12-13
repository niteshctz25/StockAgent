import base64
import io
import logging
import os
import re
import uuid
from datetime import datetime
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
import streamlit as st
import yfinance as yf
from dotenv import load_dotenv
from market_data import (
    _filter_universe,
    analyse_symbols,
    close_series,
    nse_security_master as load_nse_security_master,
)
from portfolio_data import (
    parse_groww_export,
    portfolio_totals,
)

load_dotenv()

IST = ZoneInfo("Asia/Kolkata")

st.session_state.setdefault("active_nav", "Dashboard")
st.session_state.setdefault("show_holdings", True)

st.set_page_config(page_title="StockAgent | Command Centre", page_icon=":material/query_stats:", layout="wide")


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
except Exception as exc:
    logging.exception("StockAgent PostgreSQL initialization failed")
    stockagent_db = None
    st.session_state["database_status"] = "Database unavailable"


def _activate_user(user_id: str) -> None:
    stockagent_db.touch_login(user_id)
    profile = stockagent_db.get_user_profile(user_id)
    if not profile:
        raise RuntimeError("The account could not be loaded after authentication.")
    st.session_state["user_id"] = user_id
    st.session_state["username"] = profile["username"]
    st.session_state["full_name"] = profile["full_name"]
    st.session_state["active_nav"] = "Dashboard"
    st.session_state.pop("virtual_transactions", None)
    st.rerun()


def _render_authentication() -> None:
    database_ready = bool(stockagent_db and stockagent_db.database_url())
    asset_path = Path(__file__).with_name("static") / "login-illustration.svg"
    try:
        illustration = base64.b64encode(asset_path.read_bytes()).decode("ascii")
    except OSError:
        illustration = ""

    st.markdown("""
    <style>
    [data-testid="stSidebar"], header[data-testid="stHeader"],
    [data-testid="stToolbar"], footer { display: none !important; }
    .stApp { background: #ffffff; }
    [data-testid="stMainBlockContainer"] {
        max-width: none !important;
        padding: 0 !important;
    }
    [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {
        gap: 0 !important;
    }
    .st-key-auth-left {
        min-height: 100vh;
        padding: 0 !important;
        overflow: hidden;
    }
    .auth-story {
        position: relative;
        isolation: isolate;
        overflow: hidden;
        box-sizing: border-box;
        min-height: 100vh;
        padding: clamp(36px, 6vw, 88px);
        display: flex;
        flex-direction: column;
        color: #ffffff;
        background:
            radial-gradient(ellipse at 75% 30%, rgba(14,165,233,.20), transparent 42%),
            linear-gradient(145deg, #06142E 0%, #11366B 100%);
    }
    .auth-story::after {
        content: "";
        position: absolute;
        z-index: -1;
        inset: 0;
        background-image: linear-gradient(180deg, #06142e 0%, transparent 42%, #06142e 100%);
        pointer-events: none;
    }
    .auth-story-brand, .auth-brand {
        display: flex;
        align-items: center;
        gap: 12px;
        font-size: 24px;
        font-weight: 750;
        letter-spacing: -.4px;
    }
    .auth-logo-mark {
        width: 44px;
        height: 44px;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        flex: 0 0 44px;
        border: 1px solid rgba(125,211,252,.65);
        border-radius: 13px;
        color: #ffffff;
        background: linear-gradient(145deg, #0EA5E9, #2563EB);
        box-shadow: 0 0 28px rgba(14,165,233,.35);
    }
    .auth-logo-mark svg, .auth-feature-icon {
        width: 24px;
        height: 24px;
        fill: none;
        stroke: currentColor;
        stroke-width: 2.5;
        stroke-linecap: round;
        stroke-linejoin: round;
    }
    .auth-story-copy {
        max-width: 610px;
        margin-top: clamp(45px, 9vh, 105px);
    }
    .auth-story-copy h1 {
        color: #ffffff;
        font-size: clamp(34px, 4vw, 52px);
        line-height: 1.08;
        letter-spacing: -1.4px;
        margin: 0 0 18px;
    }
    .auth-story-copy p {
        max-width: 560px;
        color: #C5D4EA;
        font-size: 17px;
        line-height: 1.7;
        margin: 0;
    }
    .auth-features {
        display: grid;
        gap: 17px;
        list-style: none;
        padding: 0;
        margin: 32px 0 0;
        color: #E8F4FF;
        font-size: 15px;
        font-weight: 550;
    }
    .auth-features li { display: flex; align-items: center; gap: 12px; }
    .auth-feature-icon {
        width: 24px;
        height: 24px;
        flex: 0 0 24px;
        color: #22D3EE;
    }
    .auth-illustration {
        position: absolute;
        left: 0;
        bottom: 0;
        width: 100%;
        height: 34%;
        object-fit: contain;
        object-position: center bottom;
        opacity: .92;
        mix-blend-mode: screen;
        pointer-events: none;
    }
    .st-key-auth-right {
        min-height: 100vh;
        box-sizing: border-box;
        display: flex;
        flex-direction: column;
        justify-content: center;
        padding: 48px clamp(24px, 9.8vw, 250px) !important;
    }
    .auth-brand {
        color: #102A43;
        font-size: 22px;
        margin-bottom: 40px;
    }
    .auth-brand .auth-logo-mark { width: 40px; height: 40px; flex-basis: 40px; }
    .auth-heading {
        color: #0B1F33;
        font-size: 32px;
        font-weight: 750;
        letter-spacing: -.7px;
        margin: 0 0 8px;
    }
    .auth-subheading {
        color: #64748B;
        font-size: 15px;
        margin: 0 0 24px;
    }
    .st-key-auth-right [role="tablist"] {
        display: flex;
        gap: 5px;
        padding: 5px;
        border-radius: 12px;
        background: #F1F5F9;
        border-bottom: 0;
    }
    .st-key-auth-right [role="tab"] {
        flex: 1 1 50%;
        height: 42px;
        border-radius: 9px;
        color: #64748B;
        font-weight: 650;
        justify-content: center;
    }
    .st-key-auth-right [role="tab"][aria-selected="true"] {
        color: #0B63E5;
        background: #FFFFFF;
        box-shadow: 0 1px 4px rgba(15,23,42,.10);
    }
    .st-key-auth-right [role="tab"][aria-selected="true"] > :last-child {
        display: none;
    }
    .st-key-auth-right [data-testid="stForm"] {
        border: 0;
        padding: 22px 0 0;
        background: transparent;
        box-shadow: none;
    }
    .st-key-auth-right [data-testid="stTextInput"] label {
        color: #243B53;
        font-size: 13px;
        font-weight: 650;
    }
    .st-key-auth-right [data-testid="stTextInput"] input {
        min-height: 48px;
        border: 1px solid #D7E1EE;
        border-radius: 10px;
        background: #FFFFFF;
    }
    .st-key-auth-right [data-testid="stTextInput"] input:focus {
        border-color: #38BDF8;
        box-shadow: 0 0 0 3px rgba(14,165,233,.14);
    }
    .st-key-auth-right [data-testid="stFormSubmitButton"] button {
        min-height: 50px;
        border: 0;
        border-radius: 10px;
        color: #FFFFFF;
        background: #0EA5E9;
        font-weight: 700;
        box-shadow: 0 8px 20px rgba(14,165,233,.20);
    }
    .st-key-auth-right [data-testid="stFormSubmitButton"] button:hover {
        color: #FFFFFF;
        background: #0284C7;
    }
    .auth-footer {
        color: #64748B;
        font-size: 10px;
        font-weight: 700;
        letter-spacing: .8px;
        text-align: center;
        margin-top: 30px;
        white-space: nowrap;
    }
    @media (max-width: 850px) {
        .st-key-auth-left, .st-key-auth-right { min-height: auto; }
        .auth-story { min-height: 480px; padding: 34px 28px 150px; }
        .auth-story-copy { margin-top: 42px; }
        .auth-story-copy h1 { font-size: 36px; }
        .auth-story-copy p { font-size: 15px; }
        .auth-illustration { height: 30%; }
        .st-key-auth-right { padding: 38px 28px 48px !important; }
        .auth-brand { margin-bottom: 25px; }
        .auth-footer { white-space: normal; }
    }
    </style>
    """, unsafe_allow_html=True)

    left_column, right_column = st.columns([1, 1], gap=None)
    with left_column.container(key="auth-left"):
        art_html = (
            f'<img class="auth-illustration" src="data:image/svg+xml;base64,{illustration}" '
            'alt="AI analyst and rising market trendlines" />'
            if illustration else ""
        )
        st.markdown(f"""
        <section class="auth-story">
          <div class="auth-story-brand">
            <span class="auth-logo-mark" aria-hidden="true">
              <svg viewBox="0 0 24 24"><rect x="4" y="12" width="3" height="8" rx="1" fill="currentColor" stroke="none"/><rect x="10.5" y="7" width="3" height="13" rx="1" fill="currentColor" stroke="none"/><rect x="17" y="3" width="3" height="17" rx="1" fill="currentColor" stroke="none"/></svg>
            </span>
            <span>StockAgent</span>
          </div>
          <div class="auth-story-copy">
            <h1>Command Centre for Smarter Investing</h1>
            <p>AI-powered portfolio intelligence, live market insights and disciplined risk assessment built for modern investors.</p>
            <ul class="auth-features">
              <li><svg class="auth-feature-icon" aria-hidden="true" viewBox="0 0 24 24"><path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z"/><path d="m19 15 .9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15Z"/></svg>AI-powered analysis</li>
              <li><svg class="auth-feature-icon" aria-hidden="true" viewBox="0 0 24 24"><path d="m3 17 6-6 4 4 8-9"/><path d="M15 6h6v6"/></svg>Real-time market signals</li>
              <li><svg class="auth-feature-icon" aria-hidden="true" viewBox="0 0 24 24"><path d="M12 3 20 6v5c0 5-3.4 8.5-8 10-4.6-1.5-8-5-8-10V6l8-3Z"/><path d="M12 8v4"/><path d="M12 16h.01"/></svg>Disciplined risk assessment</li>
            </ul>
          </div>
          {art_html}
        </section>
        """, unsafe_allow_html=True)

    with right_column.container(key="auth-right"):
        st.markdown("""
        <div class="auth-brand">
          <span class="auth-logo-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24"><rect x="4" y="12" width="3" height="8" rx="1" fill="currentColor" stroke="none"/><rect x="10.5" y="7" width="3" height="13" rx="1" fill="currentColor" stroke="none"/><rect x="17" y="3" width="3" height="17" rx="1" fill="currentColor" stroke="none"/></svg>
          </span>
          <span>StockAgent</span>
        </div>
        <h1 class="auth-heading">Welcome back</h1>
        <p class="auth-subheading">Sign in to access your Command Centre</p>
        """, unsafe_allow_html=True)
        if not database_ready:
            if st.session_state.get("database_status") == "PostgreSQL not configured":
                st.error("Sign-in and account creation require PostgreSQL. Configure DATABASE_URL to continue.")
            else:
                st.error("The PostgreSQL sign-in service is unavailable. Check the database driver and connection, then reload.")

        sign_in_tab, create_account_tab = st.tabs(["Sign In", "Create Account"])
        with sign_in_tab:
            with st.form("auth_sign_in_form", clear_on_submit=False):
                sign_in_username = st.text_input("Username", key="auth_sign_in_username", max_chars=100)
                sign_in_password = st.text_input(
                    "Password", type="password", key="auth_sign_in_password"
                )
                sign_in_submitted = st.form_submit_button(
                    "Unlock Dashboard →", type="primary", width="stretch",
                    disabled=not database_ready,
                )
            if sign_in_submitted:
                try:
                    user_id = stockagent_db.authenticate_user(sign_in_username, sign_in_password)
                    if user_id:
                        _activate_user(user_id)
                    else:
                        st.error("Username or password is incorrect.")
                except Exception:
                    logging.exception("StockAgent sign-in failed")
                    st.error("Sign-in could not be completed. Check the database service and try again.")

        with create_account_tab:
            with st.form("auth_create_account_form", clear_on_submit=False):
                full_name = st.text_input("Full name", key="auth_create_full_name", max_chars=150)
                create_username = st.text_input(
                    "Username", key="auth_create_username", max_chars=32
                )
                create_password = st.text_input(
                    "Password", type="password", key="auth_create_password"
                )
                confirm_password = st.text_input(
                    "Confirm password", type="password", key="auth_confirm_password"
                )
                create_submitted = st.form_submit_button(
                    "Create Account", type="primary", width="stretch",
                    disabled=not database_ready,
                )
            if create_submitted:
                if create_password != confirm_password:
                    st.error("Passwords do not match.")
                elif not re.fullmatch(r"[a-zA-Z0-9._-]{3,32}", create_username.strip()):
                    st.error("Username must be 3–32 characters using letters, numbers, dot, underscore, or hyphen.")
                elif not full_name.strip():
                    st.error("Enter your full name.")
                else:
                    try:
                        user_id = stockagent_db.register_user(
                            create_username, full_name, create_password
                        )
                        _activate_user(user_id)
                    except ValueError as exc:
                        st.error(str(exc))
                    except Exception:
                        logging.exception("StockAgent account creation failed")
                        st.error("Account creation could not be completed. Check the database service and try again.")

        st.markdown(
            '<p class="auth-footer">STOCKAGENT COMMAND CENTRE • ISOLATED MULTI-USER TELEMETRY</p>',
            unsafe_allow_html=True,
        )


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
    _render_authentication()
    st.stop()

if "database_status" not in st.session_state:
    st.session_state["database_status"] = "PostgreSQL ready"


@st.cache_data(ttl=86400, max_entries=2)
def nse_security_master():
    return load_nse_security_master()


@st.cache_data(ttl=86400, max_entries=2)
def nse_universe():
    master = nse_security_master()
    return sorted(set(master["symbol"].dropna().astype(str).str.strip().str.upper()))


@st.cache_data(ttl=86400, max_entries=20)
def etf_universe():
    fallbacks = [
        "NIFTYBEES", "BANKBEES", "JUNIORBEES", "GOLDBEES", "SILVERBEES",
        "ITBEES", "CPSEETF", "MOM50", "MID150BEES", "MON100"
    ]
    return sorted(set(fallbacks))


@st.cache_data(ttl=3600, max_entries=50)
def live_prices(symbols):
    symbols = tuple(sorted(set(symbols)))
    if not symbols:
        return pd.Series(dtype="float64")
    data = yf.download([f"{s}.NS" for s in symbols], period="1d", interval="5m",
                       group_by="ticker", auto_adjust=True, progress=False, threads=True)
    live = {}
    for symbol in symbols:
        try:
            if len(symbols) == 1:
                close = close_series(data, symbol, len(symbols))
            else:
                close = close_series(data, symbol, len(symbols))
            if not close.empty:
                live[symbol] = float(close.iloc[-1])
        except (KeyError, TypeError, AttributeError):
            pass
    return pd.Series(live, dtype="float64")


@st.cache_data(ttl=300, max_entries=100, show_spinner="Analyzing technical factors")
def analyse(symbols):
    return analyse_symbols(symbols)


@st.cache_data(ttl=86400, max_entries=100)
def mutual_fund_list():
    r = requests.get("https://api.mfapi.in/mf", timeout=30)
    r.raise_for_status()
    df = pd.DataFrame(r.json())
    return df.rename(columns={"schemeCode": "code", "schemeName": "name"})


@st.cache_data(ttl=3600, max_entries=100)
def mutual_fund_nav(code):
    r = requests.get(f"https://api.mfapi.in/mf/{code}", timeout=30)
    r.raise_for_status()
    payload = r.json()
    if payload.get("status") != "SUCCESS":
        return pd.DataFrame(), ""
    data = payload["data"]
    df = pd.DataFrame(data)
    df["nav"] = pd.to_numeric(df["nav"], errors="coerce")
    df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y")
    return df.sort_values("date"), payload.get("meta", {}).get("scheme_name", "")


@st.cache_data(ttl=300, max_entries=100)
def stock_candles(symbol, period="6mo"):
    return yf.download(f"{symbol}.NS", period=period, interval="1d", auto_adjust=True, progress=False)


st.markdown("""
<style>
:root { --sky:#00a8ff; --navy:#0b1f33; --bg:#f4f7fb; --card:#ffffff; --line:#dde7ef; }
.stApp { background:var(--bg); }
section[data-testid="stSidebar"] { background:#ffffff; border-right:1px solid var(--line); }
[data-testid="stMetric"] { background:#fff; border:1px solid var(--line); border-radius:14px; box-shadow:0 5px 18px rgba(27,63,88,.04); }
[data-testid="stMetricValue"] { color:#102a43; }
[data-testid="stDataFrame"] { border:1px solid var(--line); border-radius:12px; }
.stTabs [data-baseweb="tab-list"] { border-bottom:1px solid var(--line); gap:8px; overflow-x:auto; }
.stTabs [data-baseweb="tab"] { padding:10px 16px; white-space:nowrap; }
.command-header { display:flex; align-items:center; justify-content:space-between; gap:16px; margin:2px 0 14px; }
.command-title { margin:0; color:#102a43; font-size:29px; letter-spacing:-.6px; }
.command-subtitle { margin:5px 0 0; color:#64748b; font-size:13px; }
.live-badge { background:#dcfce7; color:#15803d; border-radius:999px; padding:6px 11px; font-size:12px; font-weight:700; }
.hero { background:linear-gradient(120deg,#0878c9,#00a8ff); color:#fff; border-radius:18px; padding:22px 26px; margin-bottom:16px; }
.hero h1,.hero p { color:#fff; margin:0; }
.hero p { opacity:.88; margin-top:6px; }
.status-pill { display:inline-block; border-radius:999px; background:#eaf8ff; color:#0878c9; padding:6px 11px; font-size:.82rem; }
.ai-box { background:linear-gradient(135deg,#1e3a8a,#2563eb); color:#fff; border-radius:14px; padding:18px; }
.disclaimer { color:#667085; font-size:.82rem; }
[data-testid="stMainBlockContainer"] { max-width:1450px; padding-top:1.2rem; }
header[data-testid="stHeader"] {
  background: transparent !important;
  height: 3.5rem !important;
}
.block-container {
  padding-top: 4.2rem !important;
  padding-bottom: 2rem !important;
  padding-left: 2.5rem !important;
  padding-right: 2.5rem !important;
}
div[data-testid="stTextInput"] { margin-bottom:0 !important; }
div[data-testid="stTextInput"] > div > div > input {
  border-radius:24px !important;
  border:1px solid #dce4f0 !important;
  background:#fff !important;
  padding:10px 18px !important;
  font-size:14px !important;
  color:#0f172a !important;
  box-shadow:0 2px 6px rgba(15,23,42,.04) !important;
}
.profile-badge { height:42px; display:flex; align-items:center; justify-content:flex-end; gap:12px; white-space:nowrap; }
.bell-btn { width:36px; height:36px; border:1px solid #e2e8f0; border-radius:50%; background:#fff; display:inline-flex; align-items:center; justify-content:center; font-size:16px; box-shadow:0 2px 5px rgba(15,23,42,.03); }
.avatar-circle { width:36px; height:36px; min-width:36px; border-radius:50%; background:#0b63e5; color:#fff; display:inline-flex; align-items:center; justify-content:center; font-size:13px; font-weight:700; box-shadow:0 2px 6px rgba(11,99,229,.25); }
.user-name { color:#1e293b; font-size:14px; font-weight:600; }
.portfolio-card { background:#fff;border:1px solid #e5eaf2;border-radius:16px;padding:22px 26px;box-shadow:0 4px 12px rgba(15,23,42,.03);margin-top:10px; }
.kpi-strip { display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin-top:16px; }
.kpi-pill { background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;padding:12px 16px; }
.kpi-label { font-size:12px;color:#64748b;font-weight:500; }
.kpi-val { font-size:20px;font-weight:800;color:#0f172a;margin-top:2px; }
.kpi-gain { font-size:20px;font-weight:800;color:#16a34a;margin-top:2px; }
.sync-banner { background:#eaf7ee;border:1px solid #cbead5;border-radius:12px;padding:13px 18px;display:flex;align-items:center;justify-content:space-between;margin-top:14px; }
.sync-text { color:#15803d;font-weight:600;font-size:14px;display:flex;align-items:center;gap:10px; }
.check-badge { background:#16a34a;color:white;border-radius:50%;width:22px;height:22px;display:inline-flex;align-items:center;justify-content:center;font-size:12px; }
.ai-signal-card { background:#fff;border:1px solid #e5eaf2;border-radius:14px;padding:18px 20px;box-shadow:0 3px 10px rgba(15,23,42,.03);height:100%; }
.tag-buy { background:#dcfce7;color:#15803d;padding:3px 10px;border-radius:12px;font-size:11px;font-weight:700; }
.tag-sell { background:#fee2e2;color:#b91c1c;padding:3px 10px;border-radius:12px;font-size:11px;font-weight:700; }
.tag-hold { background:#dbeafe;color:#1d4ed8;padding:3px 10px;border-radius:12px;font-size:11px;font-weight:700; }
@media (max-width:700px) {
  .block-container { padding:12px 10px 80px 10px; }
  section[data-testid="stSidebar"] { width:18rem; }
  .command-header { align-items:flex-start; }
  .command-title { font-size:22px; }
  [data-testid="stMetric"] { border-radius:12px; padding:12px 14px; }
  [data-testid="stMetricValue"] { font-size:22px; }
  .stTabs [data-baseweb="tab"] { padding:8px 10px; font-size:13px; }
  [data-testid="stColumn"] { width:100% !important; flex:1 1 100% !important; }
}
</style>
""", unsafe_allow_html=True)

now = datetime.now(IST)
display_name = st.session_state.get("full_name", st.session_state.get("username", "Investor"))
escaped_display_name = escape(display_name)
avatar_initials = "".join(part[0] for part in display_name.split()[:2]).upper() or "SA"
top_col1, _, top_col3 = st.columns([2.8, 0.8, 1.6], vertical_alignment="center")
with top_col1:
    search_query = st.text_input(
        "Search",
        placeholder="🔍  Search any stock, company or topic...",
        label_visibility="collapsed",
    )
with top_col3:
    st.markdown(f"""
        <div class="profile-badge">
            <span class="bell-btn" title="Notifications">🔔</span>
            <div class="avatar-circle">{escape(avatar_initials)}</div>
            <span class="user-name">{escaped_display_name} ⌄</span>
        </div>
    """, unsafe_allow_html=True)

st.markdown(f"""
<div style="background:linear-gradient(120deg,#e8f1fd,#d3e4fc 55%,#bdd7fb);border:1px solid #d0e1fa;border-radius:18px;padding:30px 38px;margin:16px 0 20px;overflow:hidden">
  <h1 style="margin:0;color:#0f172a;font-size:36px;letter-spacing:-.7px">📊 Stock<span style="color:#0b63e5">Agent</span></h1>
  <p style="margin:7px 0 14px;color:#475569;font-size:15px;font-weight:600">Your Market. Your Intelligence. Your Edge.</p>
  <span style="display:inline-flex;align-items:center;gap:8px;background:#0b2545;color:white;padding:7px 16px;border-radius:20px;font-size:12px;font-weight:700">📅 IST {now.strftime('%d %b %Y • %H:%M')} &nbsp; | &nbsp; <span style="height:8px;width:8px;background:#10b981;border-radius:50%"></span> Live Market</span>
</div>
""", unsafe_allow_html=True)

with st.sidebar:
    st.markdown("""
    <div style="text-align:center;padding-bottom:8px">
      <div style="font-size:23px;font-weight:800;color:#0f172a">📊 Stock<span style="color:#0b63e5">Agent</span></div>
      <div style="font-size:11px;color:#64748b">Your Market. Your Intelligence.</div>
    </div>
    """, unsafe_allow_html=True)

    nav_items = [
        ("Dashboard", "🏠"), ("My Portfolio", "💼"), ("Virtual Portfolio", "🧪"),
        ("Stocks", "📈"), ("ETFs", "🎛️"), ("Mutual Funds", "👥"),
        ("Market Intelligence", "✨"), ("Watchlist", "🔖"), ("Settings", "⚙️")
    ]
    for label, icon in nav_items:
        active = st.session_state.active_nav == label
        if st.button(f"{icon}  {label}", key=f"nav_{label}", type="primary" if active else "secondary", width="stretch"):
            st.session_state.active_nav = label
            st.rerun()

    st.caption(st.session_state.get("database_status", "PostgreSQL not configured"))

    st.markdown("""
    <div style="margin-top:16px;text-align:center;border:1px solid #dce7f9;border-radius:16px;padding:14px;background:#eef4ff">
      <div style="font-size:32px">🤖</div>
      <div style="font-weight:700;color:#0f172a">StockAgent AI</div>
      <div style="font-size:11px;color:#64748b">Your Personal<br>Market Assistant</div>
    </div>
    """, unsafe_allow_html=True)

    if st.button("Ask Anything →", type="primary", width="stretch"):
        @st.dialog("StockAgent AI — Personal Market Assistant")
        def ai_dialog():
            st.caption("Ask about your Groww holdings, sector risk, or NSE/BSE stocks.")
            question = st.text_input("Your question", placeholder="Analyze risk across my Groww holdings")
            c1, c2 = st.columns(2)
            if c1.button("Analyze portfolio risk", width="stretch"):
                question = "Analyze risk across my Groww holdings"
            if c2.button("Top performer insight", width="stretch"):
                question = "Which holding is driving the highest return?"
            if question:
                st.success(f"AI Analysis for: {question}\n\nReview sector concentration, earnings quality, price trend, volatility and verified company events. Educational analysis only.")
        ai_dialog()

    st.divider()
    st.caption("Refresh portfolio prices and AI analysis from My Portfolio.")
    if st.button(":material/logout: Sign out", width="stretch"):
        st.session_state.pop("user_id", None)
        st.session_state.pop("username", None)
        st.session_state.pop("full_name", None)
        st.session_state.pop("virtual_transactions", None)
        st.rerun()

category = st.session_state.active_nav

def render_portfolio_imports() -> None:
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
                parsed = parse_groww_export(file_bytes, uploaded_file.name)
                if parsed["asset_type"] in seen_asset_types:
                    raise ValueError(
                        "Select no more than one statement for each asset type."
                    )
                if parsed["asset_type"] == "STOCK":
                    try:
                        if master is None:
                            master = nse_security_master()
                        parsed = parse_groww_export(
                            file_bytes, uploaded_file.name, master
                        )
                    except Exception as exc:
                        logging.error(
                            "NSE security mapping unavailable during import (%s).",
                            type(exc).__name__,
                        )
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
                "Upload updated statements when your holdings change."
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

    categories = {
        "STOCK": "Stocks",
        "MUTUAL_FUND": "Mutual funds",
    }
    for asset_type, label in categories.items():
        imported_file = saved_imports.get(asset_type)
        if not imported_file:
            continue
        rows = imported_file["holdings"]
        group_totals = portfolio_totals(rows)
        st.markdown(f"**{label}**")
        st.caption(
            f"Invested ₹{group_totals['invested']:,.2f} · "
            f"Current ₹{group_totals['current_value']:,.2f} · "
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
                    float(holding["pnl"]) / invested * 100 if invested else 0
                ),
                "Price status": holding.get("quote_status", "statement"),
            })
        st.dataframe(
            pd.DataFrame(display_rows).round(2),
            hide_index=True,
            width="stretch",
            alt=f"Saved {label.lower()} holdings, current valuation, and unrealized profit or loss",
        )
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
            st.caption(f"Market values last refreshed {refreshed_time:%d %b %Y, %I:%M %p IST}")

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
    st.dataframe(
        pd.DataFrame(report_rows).round(2),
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


if category == "Dashboard":
    st.subheader("Market & portfolio overview", divider="blue")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("NIFTY 50", "24,188.65", "+0.42%", border=True)
    c2.metric("SENSEX", "79,033.49", "+0.38%", border=True)
    c3.metric("NIFTY BANK", "52,481.20", "+0.51%", border=True)
    c4.metric("Market status", "Open", "NSE delayed data possible", border=True)

    virtual_invested = 0.0
    virtual_value = 0.0
    active_positions = 0
    virtual_summary_available = True
    if stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id"):
        try:
            positions = stockagent_db.get_virtual_positions(st.session_state["user_id"])
            active_positions = len(positions)
            for position in positions:
                qty = float(position["remaining_quantity"])
                cost = float(position["cost_basis"])
                current = live_prices((position["symbol"],)).get(position["symbol"])
                virtual_invested += cost
                virtual_value += qty * float(current) if current is not None else cost
        except Exception:
            logging.exception("Could not load the dashboard virtual portfolio summary")
            virtual_summary_available = False
    virtual_pnl = virtual_value - virtual_invested
    v1, v2, v3, v4 = st.columns(4)
    if virtual_summary_available:
        v1.metric("Virtual invested", f"₹{virtual_invested:,.0f}", border=True)
        v2.metric("Virtual value", f"₹{virtual_value:,.0f}", border=True)
        v3.metric("Virtual P&L", f"₹{virtual_pnl:,.0f}", border=True)
        v4.metric("Active virtual positions", active_positions, border=True)
    else:
        st.warning("Virtual portfolio totals are unavailable because the database query failed.")
        for metric, label in zip(
            (v1, v2, v3, v4),
            ("Virtual invested", "Virtual value", "Virtual P&L", "Active virtual positions"),
        ):
            metric.metric(label, "Unavailable", border=True)
    st.info("Virtual Portfolio and actual Groww holdings are tracked separately.", icon=":material/visibility:")

if category == "Watchlist":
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
                st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", alt="Saved watchlist")
            else:
                st.info("No saved watchlist items yet.")
        except Exception:
            logging.exception("Could not load the user watchlist")
            st.warning("Your watchlist could not be loaded. Please try again later.")
    else:
        st.info("Configure DATABASE_URL to persist and isolate watchlists by user.")

if category == "Settings":
    st.subheader("Settings", divider="blue")
    c1, c2 = st.columns(2)
    c1.text_input("Full name", value=st.session_state.get("full_name", ""))
    c2.selectbox("Risk profile", ["CONSERVATIVE", "MODERATE", "AGGRESSIVE"], index=1)
    st.text_input("Database status", value=st.session_state.get("database_status", "PostgreSQL not configured"), disabled=True)
    st.caption(
        "Portfolio statements are stored per signed-in account. Keep AI API keys "
        "in private app secrets; this app does not accept Groww credentials."
    )

if category == "My Portfolio":
    render_portfolio_imports()

if category == "Stocks":
    st.subheader("NSE stock screener", divider="blue")
    try:
        universe = nse_universe()
    except Exception:
        universe = ["RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY", "SBIN", "ITC", "LT"]

    search = st.text_input("Search symbol", placeholder="Example: RELIANCE", key="stock_search")
    limit = st.selectbox("Universe scan size", [50, 100, 200], index=1)
    st.caption(
        f"Click scan to analyze up to {limit} matching symbols; search to narrow the list."
    )
    scan = st.button(
        "Scan selected NSE universe",
        key="stock_scan_button",
        type="primary",
        width="content",
    )

    if scan:
        st.session_state.pop("stock_scan_result", None)
        symbols = _filter_universe(universe, search, limit)
        st.session_state["stock_scan_result"] = analyse(tuple(symbols))
        st.session_state["stock_scan_details"] = {"limit": len(symbols)}

    result = st.session_state.get("stock_scan_result")
    if result is not None:
        if result.empty:
            st.warning("No stocks returned usable price history.")
        else:
            ranked = result.sort_values(["score", "month_pct"], ascending=False)
            details = st.session_state.get("stock_scan_details", {})
            st.caption(
                f"Last scan: {len(result)} stocks analyzed from up to "
                f"{details.get('limit', len(result))} symbols • "
                f"prices as of {ranked.date.max()}"
            )
            st.dataframe(ranked[["symbol", "price", "today_pct", "month_pct", "rsi", "volatility_pct", "score", "target_1m", "stop_loss", "action"]].round(2), hide_index=True, width="stretch", alt="Ranked NSE stocks with technical score and risk levels")

            watch_symbol = st.selectbox("Add ranked stock to watchlist", ranked["symbol"].tolist(), key="watchlist_symbol")
            if st.button("Watch selected stock", type="secondary", width="content"):
                if stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id"):
                    try:
                        stockagent_db.add_watchlist_item(st.session_state["user_id"], watch_symbol, watch_symbol, "STOCK")
                        st.success(f"{watch_symbol} saved to your watchlist.")
                    except Exception as exc:
                        st.warning(f"Could not save watchlist item: {exc}")
                else:
                    st.info("Configure DATABASE_URL to persist watchlists across sessions.")

            choice = st.selectbox("Open candlestick chart", ranked["symbol"].tolist())
            hist = stock_candles(choice, "6mo")
            if not hist.empty:
                frame = hist[["Open", "High", "Low", "Close"]].reset_index()
                frame["Date"] = frame["Date"].astype(str)
                st.echarts_chart({
                    "tooltip": {"trigger": "axis"},
                    "dataZoom": [{"type": "inside"}, {"type": "slider"}],
                    "xAxis": {"type": "category", "data": frame["Date"].tolist()},
                    "yAxis": {"scale": True},
                    "series": [{
                        "type": "candlestick",
                        "name": choice,
                        "data": frame[["Open", "Close", "Low", "High"]].values.tolist()
                    }]
                }, alt=f"Six-month candlestick chart for {choice}", height=360)
if category == "ETFs":
    st.subheader("NSE ETF screener", divider="blue")
    try:
        universe = etf_universe()
    except Exception:
        universe = ["NIFTYBEES", "BANKBEES", "JUNIORBEES", "GOLDBEES", "SILVERBEES"]

    search = st.text_input("Search symbol", placeholder="Example: NIFTYBEES", key="etf_search")
    limit = st.selectbox("Universe scan size", [50, 100, 200], index=1)
    st.caption(
        f"Click scan to analyze up to {limit} matching symbols; search to narrow the list."
    )
    scan = st.button(
        "Scan selected NSE universe",
        key="etf_scan_button",
        type="primary",
        width="content",
    )

    if scan:
        st.session_state.pop("etf_scan_result", None)
        symbols = _filter_universe(universe, search, limit)
        st.session_state["etf_scan_result"] = analyse(tuple(symbols))
        st.session_state["etf_scan_details"] = {"limit": len(symbols)}

    result = st.session_state.get("etf_scan_result")
    if result is not None:
        if result.empty:
            st.warning("No ETFs returned usable price history.")
        else:
            ranked = result.sort_values(["score", "month_pct"], ascending=False)
            details = st.session_state.get("etf_scan_details", {})
            st.caption(
                f"Last scan: {len(result)} ETFs analyzed from up to "
                f"{details.get('limit', len(result))} symbols • "
                f"prices as of {ranked.date.max()}"
            )
            st.dataframe(ranked[["symbol", "price", "today_pct", "month_pct", "rsi", "volatility_pct", "score", "target_1m", "stop_loss", "action"]].round(2), hide_index=True, width="stretch", alt="Ranked NSE ETFs with technical score and risk levels")

            watch_symbol = st.selectbox("Add ranked ETF to watchlist", ranked["symbol"].tolist(), key="watchlist_symbol")
            if st.button("Watch selected ETF", type="secondary", width="content"):
                if stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id"):
                    try:
                        stockagent_db.add_watchlist_item(st.session_state["user_id"], watch_symbol, watch_symbol, "ETF")
                        st.success(f"{watch_symbol} saved to your watchlist.")
                    except Exception as exc:
                        st.warning(f"Could not save watchlist item: {exc}")
                else:
                    st.info("Configure DATABASE_URL to persist watchlists across sessions.")

            choice = st.selectbox("Open candlestick chart", ranked["symbol"].tolist())
            hist = stock_candles(choice, "6mo")
            if not hist.empty:
                frame = hist[["Open", "High", "Low", "Close"]].reset_index()
                frame["Date"] = frame["Date"].astype(str)
                st.echarts_chart({
                    "tooltip": {"trigger": "axis"},
                    "dataZoom": [{"type": "inside"}, {"type": "slider"}],
                    "xAxis": {"type": "category", "data": frame["Date"].tolist()},
                    "yAxis": {"scale": True},
                    "series": [{
                        "type": "candlestick",
                        "name": choice,
                        "data": frame[["Open", "Close", "Low", "High"]].values.tolist()
                    }]
                }, alt=f"Six-month candlestick chart for {choice}", height=360)
if category == "Mutual Funds":
    st.subheader("Mutual fund investments", divider="blue")
    render_portfolio_imports()

if category == "Market Intelligence":
    st.subheader("Market insights and trends", divider="blue")

    with st.expander("📈 NSE stock and ETF screener", True):
        st.write("Quickly find trending stocks and ETFs based on technical analysis.")
        universe = nse_universe()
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
            f"Click scan to analyze up to {scan_size} matching symbols, not the full NSE universe."
        )
        scan_stocks = st.button(
            "Scan NSE universe",
            key="screener_scan_button",
            type="primary",
            width="stretch",
        )

        if scan_stocks:
            st.session_state.pop("screener_scan_result", None)
            with st.spinner("Scanning NSE universe..."):
                try:
                    symbols = _filter_universe(universe, search, scan_size)
                    st.session_state["screener_scan_result"] = analyse(tuple(symbols))
                    st.session_state["screener_scan_details"] = {
                        "query": search,
                        "scanned": len(symbols),
                    }
                except Exception as exc:
                    st.error(f"Error analyzing NSE universe: {exc}", icon=":material/error:")

        result = st.session_state.get("screener_scan_result")
        if result is not None:
            if result.empty:
                st.warning("No stocks returned usable price history.")
            else:
                ranked = result.sort_values(["score", "month_pct"], ascending=False)
                if limit < len(ranked):
                    ranked = ranked.head(limit)
                details = st.session_state.get("screener_scan_details", {})
                st.caption(
                    f"Last scan: {details.get('scanned', len(result))} stocks analyzed"
                    f" • showing top {len(ranked)}; click scan again to apply changed inputs"
                )
                st.dataframe(ranked[["symbol", "price", "today_pct", "month_pct", "rsi", "volatility_pct", "score", "target_1m", "stop_loss", "action"]].round(2), hide_index=True, width="stretch", alt="Ranked NSE stocks with technical score and risk levels")

                watch_symbol = st.selectbox("Add ranked stock to watchlist", ranked["symbol"].tolist(), key="watchlist_symbol_screener")
                if st.button("Watch selected stock", type="secondary", width="content"):
                    if stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id"):
                        try:
                            stockagent_db.add_watchlist_item(st.session_state["user_id"], watch_symbol, watch_symbol, "STOCK")
                            st.success(f"{watch_symbol} saved to your watchlist.")
                        except Exception as exc:
                            st.warning(f"Could not save watchlist item: {exc}")
                    else:
                        st.info("Configure DATABASE_URL to persist watchlists across sessions.")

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
if category == "Virtual Portfolio":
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
