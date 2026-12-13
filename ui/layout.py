import logging
from datetime import datetime
from html import escape

import streamlit as st

from .constants import IST
from .data import market_index_quotes


def render_shell() -> str:
    st.markdown("""
    <style>
    :root { --sky:#0284c7; --navy:#0f172a; --bg:#f8fbff; --card:#ffffff; --line:#dbeafe; }
    .stApp { background:var(--bg); }
    section[data-testid="stSidebar"] { background:#f4f9ff; border-right:1px solid var(--line); }
    [data-testid="stMetric"] { background:#fff; border:1px solid var(--line); border-radius:16px; box-shadow:0 5px 18px rgba(27,63,88,.04); }
    [data-testid="stMetricValue"] { color:#0f172a; }
    [data-testid="stDataFrame"] { border:1px solid var(--line); border-radius:12px; }
    .stTabs [data-baseweb="tab-list"] { border-bottom:1px solid var(--line); gap:8px; overflow-x:auto; }
    .stTabs [data-baseweb="tab"] { padding:10px 16px; white-space:nowrap; }
    .command-header { display:flex; align-items:center; justify-content:space-between; gap:16px; margin:2px 0 14px; }
    .command-title { margin:0; color:#0f172a; font-size:29px; letter-spacing:-.6px; }
    .command-subtitle { margin:5px 0 0; color:#64748b; font-size:13px; }
    .live-badge { background:#e0f2fe; color:#0369a1; border-radius:999px; padding:6px 11px; font-size:12px; font-weight:700; }
    .hero { background:linear-gradient(120deg,#e0f2fe,#f0f9ff); color:#0f172a; border:1px solid #dbeafe; border-radius:18px; padding:22px 26px; margin-bottom:16px; }
    .hero h1,.hero p { margin:0; }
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
    .market-strip { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; margin:10px 0 0; }
    .market-quote { background:#fff; border:1px solid #dbeafe; border-radius:14px; padding:12px 16px; box-shadow:0 3px 12px rgba(15,23,42,.03); }
    .market-quote-label { color:#64748b; font-size:12px; font-weight:650; }
    .market-quote-value { color:#0f172a; font-size:20px; font-weight:800; margin-top:2px; }
    .market-quote-change { font-size:12px; font-weight:700; }
    .market-quote-date { color:#64748b; font-size:10px; margin-top:3px; }
    .market-positive { color:#15803d; }
    .market-negative { color:#b91c1c; }
    .market-neutral { color:#64748b; }
    .market-note { color:#64748b; font-size:11px; margin-top:9px; }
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
      .market-strip { grid-template-columns:1fr; }
      [data-testid="stMetric"] { border-radius:12px; padding:12px 14px; }
      [data-testid="stMetricValue"] { font-size:22px; }
      .stTabs [data-baseweb="tab"] { padding:8px 10px; font-size:13px; }
      [data-testid="stColumn"] { width:100% !important; flex:1 1 100% !important; }
    }
    </style>
    """, unsafe_allow_html=True)

    def _submit_global_search() -> None:
        query = st.session_state.get("global_market_search", "").strip()
        if query:
            st.session_state["screener_search"] = query
            st.session_state["active_nav"] = "Market Intelligence"


    now = datetime.now(IST)
    display_name = st.session_state.get("full_name", st.session_state.get("username", "Investor"))
    escaped_display_name = escape(display_name)
    avatar_initials = "".join(part[0] for part in display_name.split()[:2]).upper() or "SA"
    top_col1, _, top_col3 = st.columns([2.8, 0.8, 1.6], vertical_alignment="center")
    with top_col1:
        search_query = st.text_input(
            "Search",
            placeholder="🔍  Search a stock or ETF symbol...",
            label_visibility="collapsed",
            key="global_market_search",
            on_change=_submit_global_search,
        )
    with top_col3:
        st.markdown(f"""
            <div class="profile-badge">
                <div class="avatar-circle">{escape(avatar_initials)}</div>
                <span class="user-name">{escaped_display_name} ⌄</span>
            </div>
        """, unsafe_allow_html=True)

    st.markdown(f"""
    <div class="hero">
      <h1 style="color:#0f172a;font-size:30px;letter-spacing:-.6px">Stock<span style="color:#0284c7">Agent</span></h1>
      <p style="color:#475569;font-size:14px;font-weight:600">Your Market. Your Intelligence. Your Edge.</p>
      <span class="status-pill">IST {now.strftime('%d %b %Y · %H:%M')} · market quotes may be delayed</span>
    </div>
    """, unsafe_allow_html=True)

    try:
        index_quotes = market_index_quotes()
    except Exception:
        logging.exception("Market index quotes could not be loaded")
        index_quotes = {}

    quote_cards = []
    for index_name in ("NIFTY 50", "SENSEX", "NIFTY BANK"):
        quote = index_quotes.get(index_name)
        if quote:
            price_text = f"{float(quote['price']):,.2f}"
            change = quote.get("change_pct")
            quote_date_text = f"As of {quote.get('as_of', 'date unavailable')}"
            change_text = f"{float(change):+.2f}%" if change is not None else "Change unavailable"
            change_class = (
                "market-positive" if change is not None and float(change) > 0
                else "market-negative" if change is not None and float(change) < 0
                else "market-neutral"
            )
        else:
            price_text = "Unavailable"
            change_text = "Quote feed unavailable"
            quote_date_text = "Data date unavailable"
            change_class = "market-neutral"
        quote_cards.append(
            f'<div class="market-quote"><div class="market-quote-label">{escape(index_name)}</div>'
            f'<div class="market-quote-value">{escape(price_text)}</div>'
            f'<div class="market-quote-change {change_class}">{escape(change_text)}</div>'
            f'<div class="market-quote-date">{escape(quote_date_text)}</div></div>'
        )
    st.markdown(
        '<div class="market-strip">' + "".join(quote_cards) + "</div>"
        '<div class="market-note">Source: Yahoo Finance · daily quotes may be delayed</div>',
        unsafe_allow_html=True,
    )

    with st.sidebar:
        st.markdown("""
        <div style="text-align:center;padding-bottom:8px">
          <div style="font-size:23px;font-weight:800;color:#0f172a">📊 Stock<span style="color:#0b63e5">Agent</span></div>
          <div style="font-size:11px;color:#64748b">Your Market. Your Intelligence.</div>
        </div>
        """, unsafe_allow_html=True)

        nav_items = [
            ("Dashboard", "🏠"),
            ("My Portfolio", "💼"),
            ("Virtual Portfolio", "🧪"),
            ("Market Intelligence", "✨"),
            ("Watchlist", "🔖"),
            ("Settings", "⚙️"),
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
          <div style="font-size:11px;color:#64748b">Portfolio research<br>and saved reports</div>
        </div>
        """, unsafe_allow_html=True)

        if st.button("View portfolio analysis →", type="primary", width="stretch"):
            st.session_state["active_nav"] = "My Portfolio"
            st.rerun()

        st.divider()
        st.caption("Refresh portfolio prices and AI analysis from My Portfolio.")
        if st.button(":material/logout: Sign out", width="stretch"):
            st.session_state.pop("user_id", None)
            st.session_state.pop("authenticated", None)
            st.session_state.pop("username", None)
            st.session_state.pop("full_name", None)
            st.session_state.pop("virtual_transactions", None)
            st.rerun()

    return st.session_state.active_nav
