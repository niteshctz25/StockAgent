import logging
from datetime import datetime
from html import escape

import streamlit as st

from .constants import IST
from .data import market_index_quotes


def render_shell() -> str:
    st.markdown("""
    <style>
    :root {
      --sky:#0284c7; --sky-light:#e0f2fe; --blue:#2563eb; --navy:#0f172a;
      --bg:#f8fbff; --card:#ffffff; --line:#dbeafe;
      --float-shadow: 0 10px 28px rgba(14,165,233,.09), 0 2px 8px rgba(15,23,42,.04);
      --float-shadow-hover: 0 16px 36px rgba(2,132,199,.16), 0 4px 12px rgba(15,23,42,.06);
    }
    @keyframes float-orb {
      0%, 100% { transform: translateY(0px) scale(1); }
      50% { transform: translateY(-10px) scale(1.03); }
    }
    @keyframes pulse-dot {
      0%, 100% { opacity: 1; transform: scale(1); box-shadow: 0 0 0 0 rgba(2,132,199,.45); }
      50% { opacity: .8; transform: scale(1.08); box-shadow: 0 0 0 6px rgba(2,132,199,0); }
    }
    .stApp {
      background:
        radial-gradient(circle at 12% 10%, rgba(186,230,253,.42), transparent 34%),
        radial-gradient(circle at 88% 8%, rgba(219,234,254,.55), transparent 32%),
        var(--bg);
    }
    section[data-testid="stSidebar"] {
      background: rgba(244,249,255,.92);
      backdrop-filter: blur(14px);
      -webkit-backdrop-filter: blur(14px);
      border-right: 1px solid var(--line);
    }
    section[data-testid="stSidebar"] [data-testid="stButton"] button {
      border-radius: 12px;
      transition: transform .18s ease, box-shadow .18s ease, background-color .18s ease;
    }
    section[data-testid="stSidebar"] [data-testid="stButton"] button:hover {
      transform: translateX(3px);
      box-shadow: 0 6px 16px rgba(2,132,199,.12);
    }
    [data-testid="stMetric"] {
      background: rgba(255,255,255,.94);
      border: 1px solid rgba(219,234,254,.95);
      border-radius: 16px;
      padding: 16px 18px;
      height: 100%;
      min-height: 164px;
      box-shadow: var(--float-shadow);
      transition: transform .2s ease, box-shadow .2s ease, border-color .2s ease;
    }
    [data-testid="stMetric"]:hover {
      transform: translateY(-3px);
      box-shadow: var(--float-shadow-hover);
      border-color: #93c5fd;
    }
    [data-testid="stMetricValue"] { color:#0f172a; }
    [data-testid="stDataFrame"] {
      border: 1px solid rgba(219,234,254,.95);
      border-radius: 14px;
      overflow: hidden;
      background: #fff;
      box-shadow: var(--float-shadow);
    }
    [data-testid="stExpander"] {
      background: rgba(255,255,255,.92);
      border: 1px solid rgba(219,234,254,.95) !important;
      border-radius: 16px !important;
      box-shadow: var(--float-shadow);
      transition: box-shadow .2s ease, border-color .2s ease;
    }
    [data-testid="stExpander"]:hover {
      box-shadow: var(--float-shadow-hover);
      border-color: #bae6fd !important;
    }
    [data-testid="stButton"] button {
      transition: transform .18s ease, box-shadow .18s ease, background-color .18s ease;
    }
    [data-testid="stButton"] button:hover {
      transform: translateY(-1px);
    }
    .stTabs [data-baseweb="tab-list"] {
      border-bottom: 1px solid var(--line);
      gap: 8px;
      overflow-x: auto;
      background: rgba(255,255,255,.72);
      padding: 6px;
      border-radius: 14px;
      box-shadow: 0 4px 14px rgba(15,23,42,.04);
    }
    .stTabs [data-baseweb="tab"] {
      padding: 10px 16px;
      white-space: nowrap;
      border-radius: 10px;
      transition: background-color .18s ease, color .18s ease;
    }
    .command-header { display:flex; align-items:center; justify-content:space-between; gap:16px; margin:2px 0 14px; }
    .command-title { margin:0; color:#0f172a; font-size:29px; letter-spacing:-.6px; }
    .command-subtitle { margin:5px 0 0; color:#64748b; font-size:13px; }
    .live-badge { background:#e0f2fe; color:#0369a1; border-radius:999px; padding:6px 11px; font-size:12px; font-weight:700; }
    .hero {
      position: relative;
      overflow: hidden;
      background:
        radial-gradient(circle at 88% 20%, rgba(14,165,233,.20), transparent 36%),
        radial-gradient(circle at 10% 90%, rgba(37,99,235,.10), transparent 38%),
        linear-gradient(120deg,#e0f2fe,#f0f9ff 58%,#ffffff);
      color:#0f172a;
      border:1px solid rgba(186,230,253,.95);
      border-radius:20px;
      padding:22px 28px;
      margin:14px 0 16px;
      box-shadow: var(--float-shadow);
      transition: transform .22s ease, box-shadow .22s ease;
    }
    .hero:hover {
      transform: translateY(-2px);
      box-shadow: var(--float-shadow-hover);
    }
    .hero::after {
      content: "";
      position: absolute;
      right: -30px;
      top: -40px;
      width: 150px;
      height: 150px;
      border-radius: 50%;
      background: radial-gradient(circle, rgba(2,132,199,.18), transparent 70%);
      animation: float-orb 6s ease-in-out infinite;
      pointer-events: none;
    }
    .hero h1,.hero p { margin:0; position:relative; z-index:1; }
    .hero p { opacity:.88; margin-top:6px; }
    .status-pill {
      position: relative;
      z-index: 1;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      margin-top: 12px;
      border-radius: 999px;
      background: rgba(255,255,255,.88);
      border: 1px solid #bae6fd;
      color: #0369a1;
      padding: 6px 13px;
      font-size: .8rem;
      font-weight: 600;
      box-shadow: 0 4px 12px rgba(2,132,199,.08);
    }
    .pulse-dot {
      width: 8px;
      height: 8px;
      min-width: 8px;
      border-radius: 50%;
      background: #0284c7;
      display: inline-block;
      animation: pulse-dot 2.2s ease-in-out infinite;
    }
    .ai-box { background:linear-gradient(135deg,#1e3a8a,#2563eb); color:#fff; border-radius:14px; padding:18px; }
    .disclaimer { color:#667085; font-size:.82rem; }
    [data-testid="stMainBlockContainer"] { max-width:1450px; padding-top:1.2rem; }
    header[data-testid="stHeader"] {
      background: rgba(248,251,255,.78) !important;
      backdrop-filter: blur(10px);
      -webkit-backdrop-filter: blur(10px);
      height: 3.4rem !important;
    }
    .block-container {
      padding-top: 4.1rem !important;
      padding-bottom: 5.5rem !important;
      padding-left: 2.5rem !important;
      padding-right: 2.5rem !important;
    }
    .st-key-floating-topbar {
      background: rgba(255,255,255,.88);
      backdrop-filter: blur(14px);
      -webkit-backdrop-filter: blur(14px);
      border: 1px solid rgba(219,234,254,.95);
      border-radius: 18px;
      padding: 8px 14px !important;
      box-shadow: 0 12px 32px rgba(15,23,42,.08);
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
      transition: border-color .18s ease, box-shadow .18s ease;
    }
    div[data-testid="stTextInput"] > div > div > input:focus {
      border-color: #0284c7 !important;
      box-shadow: 0 0 0 3px rgba(14,165,233,.16) !important;
    }
    .profile-badge { height:42px; display:flex; align-items:center; justify-content:flex-end; gap:12px; white-space:nowrap; }
    .avatar-circle { width:36px; height:36px; min-width:36px; border-radius:50%; background:linear-gradient(145deg,#0ea5e9,#2563eb); color:#fff; display:inline-flex; align-items:center; justify-content:center; font-size:13px; font-weight:700; box-shadow:0 4px 12px rgba(14,165,233,.32); }
    .user-name { color:#1e293b; font-size:14px; font-weight:600; }
    .market-strip { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px; margin:10px 0 0; }
    .market-quote {
      background: rgba(255,255,255,.95);
      border: 1px solid rgba(219,234,254,.95);
      border-top: 3px solid #0284c7;
      border-radius: 16px;
      padding: 14px 18px;
      box-shadow: var(--float-shadow);
      transition: transform .2s ease, box-shadow .2s ease, border-color .2s ease;
    }
    .market-quote:hover {
      transform: translateY(-4px);
      box-shadow: var(--float-shadow-hover);
      border-color: #93c5fd;
    }
    .market-quote.positive-card { border-top-color: #16a34a; }
    .market-quote.negative-card { border-top-color: #dc2626; }
    .market-quote-label { color:#64748b; font-size:12px; font-weight:650; }
    .market-quote-value { color:#0f172a; font-size:21px; font-weight:800; margin-top:2px; }
    .market-quote-change { font-size:12px; font-weight:700; }
    .market-quote-date { color:#64748b; font-size:10px; margin-top:3px; }
    .market-positive { color:#15803d; }
    .market-negative { color:#b91c1c; }
    .market-neutral { color:#64748b; }
    .market-note { color:#64748b; font-size:11px; margin-top:9px; }
    .portfolio-card { background:#fff;border:1px solid #e5eaf2;border-radius:16px;padding:22px 26px;box-shadow:var(--float-shadow);margin-top:10px; }
    .kpi-strip { display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin-top:16px; }
    .kpi-pill { background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;padding:12px 16px; }
    .kpi-label { font-size:12px;color:#64748b;font-weight:500; }
    .kpi-val { font-size:20px;font-weight:800;color:#0f172a;margin-top:2px; }
    .kpi-gain { font-size:20px;font-weight:800;color:#16a34a;margin-top:2px; }
    .sync-banner { background:#eaf7ee;border:1px solid #cbead5;border-radius:12px;padding:13px 18px;display:flex;align-items:center;justify-content:space-between;margin-top:14px; }
    .sync-text { color:#15803d;font-weight:600;font-size:14px;display:flex;align-items:center;gap:10px; }
    .check-badge { background:#16a34a;color:white;border-radius:50%;width:22px;height:22px;display:inline-flex;align-items:center;justify-content:center;font-size:12px; }
    .ai-signal-card { background:#fff;border:1px solid #e5eaf2;border-radius:14px;padding:18px 20px;box-shadow:var(--float-shadow);height:100%;transition:transform .2s ease, box-shadow .2s ease; }
    .ai-signal-card:hover { transform:translateY(-3px); box-shadow:var(--float-shadow-hover); }
    .tag-buy { background:#dcfce7;color:#15803d;padding:3px 10px;border-radius:12px;font-size:11px;font-weight:700; }
    .tag-sell { background:#fee2e2;color:#b91c1c;padding:3px 10px;border-radius:12px;font-size:11px;font-weight:700; }
    .tag-hold { background:#dbeafe;color:#1d4ed8;padding:3px 10px;border-radius:12px;font-size:11px;font-weight:700; }
    .st-key-floating-dock {
      position: sticky;
      top: 0.75rem;
      z-index: 60;
      width: fit-content;
      max-width: 100%;
      margin: 12px auto 4px;
      background: rgba(255,255,255,.88);
      backdrop-filter: blur(18px);
      -webkit-backdrop-filter: blur(18px);
      border: 1px solid rgba(186,230,253,.95);
      border-radius: 999px;
      padding: 6px 10px !important;
      box-shadow: 0 12px 30px rgba(2,132,199,.15), 0 4px 12px rgba(15,23,42,.06);
    }
    .st-key-floating-dock [data-testid="stHorizontalBlock"] {
      gap: 6px !important;
      align-items: center !important;
      justify-content: center !important;
      flex-wrap: nowrap !important;
    }
    .st-key-floating-dock [data-testid="stColumn"] {
      width: auto !important;
      min-width: 0 !important;
      flex: 0 0 auto !important;
    }
    .st-key-floating-dock [data-testid="stButton"] button {
      border-radius: 999px !important;
      padding: 6px 14px !important;
      min-height: 36px !important;
      font-size: 13px !important;
      font-weight: 600 !important;
      white-space: nowrap !important;
      border: 1px solid transparent !important;
    }
    .st-key-floating-dock [data-testid="stButton"] button:hover {
      transform: translateY(-2px);
      box-shadow: 0 6px 16px rgba(2,132,199,.22);
    }
    @media (max-width:700px) {
      .block-container { padding: 3.9rem 10px 3rem 10px !important; }
      section[data-testid="stSidebar"] { width:18rem; }
      .st-key-floating-topbar { padding: 8px 10px !important; }
      .status-pill { border-radius: 14px; font-size: .74rem; padding: 6px 11px; }
      .command-header { align-items:flex-start; }
      .command-title { font-size:22px; }
      .market-strip { grid-template-columns:1fr; }
      [data-testid="stMetric"] { border-radius:12px; padding:12px 14px; }
      [data-testid="stMetricValue"] { font-size:22px; }
      .stTabs [data-baseweb="tab"] { padding:8px 10px; font-size:13px; }
      [data-testid="stColumn"] { width:100% !important; flex:1 1 100% !important; }
      .st-key-floating-dock {
        width: 100%;
        padding: 4px 5px !important;
        margin: 10px auto 4px;
        border-radius: 16px;
        overflow-x: auto;
      }
      .st-key-floating-dock [data-testid="stHorizontalBlock"] {
        gap: 3px !important;
        justify-content: space-between !important;
      }
      .st-key-floating-dock [data-testid="stColumn"] {
        width: auto !important;
        flex: 1 1 0 !important;
      }
      .st-key-floating-dock [data-testid="stButton"] button {
        padding: 6px 2px !important;
        font-size: 10.5px !important;
        min-height: 44px !important;
        width: 100% !important;
      }
      .st-key-floating-dock [data-testid="stButton"] button > div {
        flex-direction: column !important;
        gap: 2px !important;
        align-items: center !important;
        justify-content: center !important;
      }
      .st-key-floating-dock [data-testid="stButton"] button p {
        font-size: 10px !important;
        line-height: 1.1 !important;
        margin: 0 !important;
      }
    }
    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after {
        animation: none !important;
        transition: none !important;
      }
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
    with st.container(key="floating-topbar"):
        top_col1, _, top_col3 = st.columns([2.8, 0.8, 1.6], vertical_alignment="center")
        with top_col1:
            st.text_input(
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
                    <span class="user-name">{escaped_display_name}</span>
                </div>
            """, unsafe_allow_html=True)

    st.markdown(f"""
    <div class="hero">
      <h1 style="color:#0f172a;font-size:30px;letter-spacing:-.6px">Stock<span style="color:#0284c7">Agent</span></h1>
      <p style="color:#475569;font-size:14px;font-weight:600">Your Market. Your Intelligence. Your Edge.</p>
      <span class="status-pill"><span class="pulse-dot" aria-hidden="true"></span>IST {now.strftime('%d %b %Y · %H:%M')} · market quotes may be delayed</span>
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
        card_modifier = ""
        if quote:
            price_text = f"{float(quote['price']):,.2f}"
            change = quote.get("change_pct")
            quote_date_text = f"As of {quote.get('as_of', 'date unavailable')}"
            change_text = f"{float(change):+.2f}%" if change is not None else "Change unavailable"
            if change is not None and float(change) > 0:
                change_class = "market-positive"
                card_modifier = " positive-card"
            elif change is not None and float(change) < 0:
                change_class = "market-negative"
                card_modifier = " negative-card"
            else:
                change_class = "market-neutral"
        else:
            price_text = "Unavailable"
            change_text = "Quote feed unavailable"
            quote_date_text = "Data date unavailable"
            change_class = "market-neutral"
        quote_cards.append(
            f'<div class="market-quote{card_modifier}"><div class="market-quote-label">{escape(index_name)}</div>'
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
        <div style="margin-top:6px;text-align:center;border:1px solid #dce7f9;border-radius:14px;padding:10px 12px;background:linear-gradient(145deg,#eef4ff,#ffffff);box-shadow:0 6px 16px rgba(14,165,233,.08)">
          <div style="font-size:24px;line-height:1.1">🤖</div>
          <div style="font-weight:700;color:#0f172a;font-size:13px">StockAgent AI</div>
          <div style="font-size:11px;color:#64748b">Portfolio research & saved reports</div>
        </div>
        """, unsafe_allow_html=True)

        if st.button("View portfolio analysis →", type="primary", width="stretch"):
            st.session_state["active_nav"] = "My Portfolio"
            st.rerun()

        st.divider()
        st.caption("Refresh prices and AI reports from My Portfolio.")
        if st.button(":material/logout: Sign out", width="stretch"):
            for session_key in (
                "user_id",
                "authenticated",
                "username",
                "full_name",
                "risk_profile",
                "active_nav",
                "global_market_search",
                "screener_search",
                "screener_scan_result",
                "screener_scan_details",
                "portfolio_refresh_notice",
                "virtual_trade_notice",
                "virtual_last_auto_analysis",
                "virtual_transactions",
            ):
                st.session_state.pop(session_key, None)
            st.rerun()

    dock_items = [
        ("Dashboard", ":material/home: Home"),
        ("My Portfolio", ":material/work: Portfolio"),
        ("Virtual Portfolio", ":material/science: Virtual"),
        ("Market Intelligence", ":material/insights: Markets"),
        ("Watchlist", ":material/bookmark: Watch"),
    ]
    with st.container(key="floating-dock"):
        dock_cols = st.columns(len(dock_items))
        for col, (route, short_label) in zip(dock_cols, dock_items):
            with col:
                is_active = st.session_state.active_nav == route
                if st.button(
                    short_label,
                    key=f"dock_{route}",
                    type="primary" if is_active else "secondary",
                ):
                    st.session_state.active_nav = route
                    st.rerun()

    return st.session_state.active_nav
