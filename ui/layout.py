import logging
from datetime import datetime
from html import escape

import pandas as pd
import streamlit as st

from .constants import IST
from .data import market_index_quotes
from .session import flush_pending_cookie, perform_logout


def _format_ist_dt(value) -> str:
    if value is None or pd.isna(value):
        return "—"
    try:
        ts = pd.Timestamp(value)
        if ts.tzinfo is None:
            ts = ts.tz_localize("UTC")
        return f"{ts.tz_convert(IST):%d %b %Y, %I:%M %p IST}"
    except Exception:
        return "—"


@st.dialog("My Profile")
def _open_profile_dialog() -> None:
    full_name = str(st.session_state.get("full_name", st.session_state.get("username", "Investor")))
    username = str(st.session_state.get("username", ""))
    risk = str(st.session_state.get("risk_profile", "MODERATE")).upper()
    role = str(st.session_state.get("user_role", "USER")).upper()
    initials = "".join(part[0] for part in full_name.split()[:2]).upper() or "SA"
    st.markdown(
        f"""
        <div style="display:flex;align-items:center;gap:14px;padding:6px 0 14px;border-bottom:1px solid #e2e8f0;margin-bottom:14px">
          <div class="avatar-circle" style="width:52px;height:52px;min-width:52px;font-size:18px">{escape(initials)}</div>
          <div style="min-width:0">
            <div style="font-size:18px;font-weight:800;color:#0f172a">{escape(full_name)}</div>
            <div style="font-size:13px;color:#64748b">@{escape(username)} · {escape(role.title())}</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c1, c2 = st.columns(2)
    c1.metric("Risk profile", risk.title(), border=True)
    c2.metric("Account role", role.title(), border=True)
    st.caption(f"**Account created:** {_format_ist_dt(st.session_state.get('user_created_at'))}")
    st.caption(f"**Last login:** {_format_ist_dt(st.session_state.get('user_last_login_at'))}")
    st.caption(f"**Current session expires:** {_format_ist_dt(st.session_state.get('session_expires_at'))}")
    if st.button("⚙️  Open Settings", key="profile_dlg_settings", type="primary", width="stretch"):
        st.session_state["active_nav"] = "Settings"
        st.rerun()


@st.dialog("Confirm logout")
def _open_logout_confirmation_dialog(stockagent_db) -> None:
    st.write("Are you sure you want to log out of **StockAgent**?")
    st.caption("Your saved portfolio and virtual holdings remain permanently stored in your account.")
    col_cancel, col_confirm = st.columns(2)
    with col_cancel:
        if st.button("Cancel", key="logout_dlg_cancel", type="secondary", width="stretch"):
            st.rerun()
    with col_confirm:
        if st.button("Yes, log out", key="logout_dlg_confirm", type="primary", width="stretch"):
            perform_logout(stockagent_db, revoke_all=False)
    if st.button("Log out from all devices", key="logout_dlg_all", type="secondary", width="stretch"):
        perform_logout(stockagent_db, revoke_all=True)


def render_shell(stockagent_db=None) -> str:
    flush_pending_cookie()
    st.markdown("""
    <style>
    :root {
      --sky:#0284c7; --sky-light:#e0f2fe; --blue:#2563eb; --navy:#0b1f3a;
      --ink:#0f172a; --muted:#64748b; --bg:#f4f8fd; --card:#ffffff;
      --line:#dbe7f5; --soft-line:#e2e8f0;
      --up:#15803d; --up-bg:#dcfce7; --down:#b91c1c; --down-bg:#fee2e2;
      --float-shadow: 0 10px 28px rgba(15,23,42,.06), 0 2px 6px rgba(14,165,233,.05);
      --float-shadow-hover: 0 18px 38px rgba(11,31,58,.12), 0 4px 14px rgba(2,132,199,.10);
      --navy-grad: linear-gradient(135deg, #0b1f3a 0%, #153560 58%, #0284c7 100%);
    }
    @keyframes float-orb {
      0%, 100% { transform: translate3d(0, 0, 0) scale(1); }
      50% { transform: translate3d(0, -14px, 0) scale(1.04); }
    }
    @keyframes drift-motif {
      0%, 100% { transform: translate3d(0, 0, 0) rotate(0deg); }
      50% { transform: translate3d(10px, -16px, 0) rotate(2deg); }
    }
    @keyframes drift-motif-alt {
      0%, 100% { transform: translate3d(0, 0, 0) rotate(0deg); }
      50% { transform: translate3d(-12px, 12px, 0) rotate(-2deg); }
    }
    @keyframes ambient-bg {
      0%, 100% { background-position: 0% 50%; }
      50% { background-position: 100% 50%; }
    }
    @keyframes fade-slide-up {
      from { opacity: 0; transform: translate3d(0, 12px, 0); }
      to { opacity: 1; transform: translate3d(0, 0, 0); }
    }
    @keyframes pulse-dot {
      0%, 100% { opacity: 1; transform: scale(1); box-shadow: 0 0 0 0 rgba(2,132,199,.45); }
      50% { opacity: .82; transform: scale(1.08); box-shadow: 0 0 0 6px rgba(2,132,199,0); }
    }
    @keyframes badge-pop {
      0% { transform: scale(.96); opacity: .7; }
      100% { transform: scale(1); opacity: 1; }
    }
    @keyframes shimmer-sweep {
      0% { transform: translateX(-100%); }
      100% { transform: translateX(100%); }
    }
    .stApp {
      background:
        radial-gradient(circle at 12% 8%, rgba(186,230,253,.46), transparent 36%),
        radial-gradient(circle at 90% 6%, rgba(219,234,254,.55), transparent 34%),
        radial-gradient(circle at 75% 88%, rgba(224,242,254,.45), transparent 40%),
        linear-gradient(125deg, #f4f8fd 0%, #f8fbff 48%, #eef6ff 100%);
      background-size: 160% 160%;
      animation: ambient-bg 24s ease-in-out infinite;
      overflow-x: clip;
    }
    .sa-ambient-bg {
      position: fixed;
      inset: 0;
      pointer-events: none;
      z-index: 0;
      overflow: hidden;
    }
    .sa-orb {
      position: absolute;
      border-radius: 50%;
      filter: blur(2px);
      opacity: .55;
      animation: float-orb 12s ease-in-out infinite;
    }
    .sa-orb-1 {
      width: 240px; height: 240px;
      top: 10%; right: 6%;
      background: radial-gradient(circle, rgba(14,165,233,.16), transparent 72%);
    }
    .sa-orb-2 {
      width: 290px; height: 290px;
      bottom: 8%; left: 16%;
      background: radial-gradient(circle, rgba(37,99,235,.10), transparent 72%);
      animation-delay: -5s;
    }
    .sa-motif {
      position: absolute;
      opacity: .09;
      color: #0284c7;
      animation: drift-motif 18s ease-in-out infinite;
    }
    .sa-motif-chart { top: 18%; right: 4%; width: 180px; }
    .sa-motif-candles { bottom: 14%; right: 12%; width: 160px; animation-name: drift-motif-alt; animation-duration: 21s; }
    .sa-motif-wave { top: 52%; left: 2%; width: 170px; animation-delay: -7s; }
    [data-testid="stAppViewContainer"] > .main,
    [data-testid="stMain"] {
      position: relative;
      z-index: 1;
    }
    section[data-testid="stSidebar"] {
      background: rgba(246,250,255,.94);
      backdrop-filter: blur(16px);
      -webkit-backdrop-filter: blur(16px);
      border-right: 1px solid var(--line);
      z-index: 2;
    }
    section[data-testid="stSidebar"] [data-testid="stButton"] button {
      border-radius: 12px;
      transition: transform .18s ease, box-shadow .18s ease, background-color .18s ease, border-color .18s ease;
    }
    section[data-testid="stSidebar"] [data-testid="stButton"] button:hover {
      transform: translateX(3px);
      box-shadow: 0 6px 16px rgba(2,132,199,.12);
    }
    [data-testid="stMetric"] {
      background: rgba(255,255,255,.95);
      border: 1px solid rgba(219,231,245,.95);
      border-radius: 16px;
      padding: 16px 18px;
      height: 100%;
      min-height: 132px;
      box-shadow: var(--float-shadow);
      animation: fade-slide-up .42s ease both;
      transition: transform .22s ease, box-shadow .22s ease, border-color .22s ease;
    }
    [data-testid="stMetric"]:hover {
      transform: translateY(-3px);
      box-shadow: var(--float-shadow-hover);
      border-color: #93c5fd;
    }
    [data-testid="stMetricValue"] { color: var(--ink); }
    [data-testid="stDataFrame"] {
      border: 1px solid rgba(219,231,245,.95);
      border-radius: 16px;
      overflow: hidden;
      background: #fff;
      box-shadow: var(--float-shadow);
      animation: fade-slide-up .45s ease both;
    }
    [data-testid="stExpander"] {
      background: rgba(255,255,255,.96);
      border: 1px solid rgba(219,231,245,.95) !important;
      border-radius: 18px !important;
      box-shadow: var(--float-shadow);
      overflow: hidden;
      transition: box-shadow .22s ease, border-color .22s ease, transform .22s ease;
      animation: fade-slide-up .42s ease both;
    }
    [data-testid="stExpander"]:hover {
      box-shadow: var(--float-shadow-hover);
      border-color: #93c5fd !important;
    }
    [data-testid="stExpander"] details > summary {
      padding: 12px 16px !important;
      font-weight: 700 !important;
      color: var(--ink) !important;
      transition: background-color .18s ease;
    }
    [data-testid="stExpander"] details > summary:hover {
      background-color: rgba(224,242,254,.35);
    }
    [data-testid="stExpander"] details[open] > div {
      animation: fade-slide-up .26s ease both;
    }
    [data-testid="stButton"] button {
      border-radius: 12px;
      transition: transform .18s cubic-bezier(.22,1,.36,1), box-shadow .18s ease, background-color .18s ease, border-color .18s ease;
    }
    [data-testid="stButton"] button:hover {
      transform: translateY(-1.5px);
    }
    [data-testid="stButton"] button:active {
      transform: translateY(0px) scale(.985);
    }
    .stTabs [data-baseweb="tab-list"] {
      border-bottom: 1px solid var(--line);
      gap: 8px;
      overflow-x: auto;
      background: rgba(255,255,255,.82);
      padding: 6px;
      border-radius: 14px;
      box-shadow: 0 4px 14px rgba(15,23,42,.04);
    }
    .stTabs [data-baseweb="tab"] {
      padding: 10px 16px;
      white-space: nowrap;
      border-radius: 10px;
      transition: background-color .18s ease, color .18s ease, transform .18s ease;
    }
    .stTabs [data-baseweb="tab"]:hover { transform: translateY(-1px); }
    .command-header { display:flex; align-items:center; justify-content:space-between; gap:16px; margin:2px 0 14px; }
    .command-title { margin:0; color:#0f172a; font-size:28px; letter-spacing:-.6px; }
    .command-subtitle { margin:5px 0 0; color:#64748b; font-size:13px; }
    .live-badge { background:#e0f2fe; color:#0369a1; border-radius:999px; padding:6px 11px; font-size:12px; font-weight:700; }
    .hero {
      position: relative;
      overflow: hidden;
      width: 100%;
      box-sizing: border-box;
      background:
        radial-gradient(circle at 88% 20%, rgba(14,165,233,.20), transparent 36%),
        radial-gradient(circle at 10% 90%, rgba(37,99,235,.09), transparent 38%),
        linear-gradient(120deg,#e0f2fe,#f0f9ff 58%,#ffffff);
      color:#0f172a;
      border:1px solid rgba(186,230,253,.95);
      border-radius:20px;
      padding:20px 26px;
      margin:14px 0 14px;
      box-shadow: var(--float-shadow);
      animation: fade-slide-up .38s ease both;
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
      width: 160px;
      height: 160px;
      border-radius: 50%;
      background: radial-gradient(circle, rgba(2,132,199,.18), transparent 70%);
      animation: float-orb 7s ease-in-out infinite;
      pointer-events: none;
    }
    .hero h1,.hero p { margin:0; position:relative; z-index:1; }
    .hero p { opacity:.9; margin-top:5px; }
    .status-pill {
      position: relative;
      z-index: 1;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      margin-top: 11px;
      border-radius: 999px;
      background: rgba(255,255,255,.92);
      border: 1px solid #bae6fd;
      color: #0369a1;
      padding: 5px 12px;
      font-size: .78rem;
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
    .ai-box { background:linear-gradient(135deg,#0b1f3a,#2563eb); color:#fff; border-radius:14px; padding:18px; }
    .disclaimer { color:#667085; font-size:.82rem; }
    [data-testid="stMainBlockContainer"], .block-container {
      width: 100% !important;
      max-width: 1380px !important;
      box-sizing: border-box !important;
      padding-top: 3.9rem !important;
      padding-bottom: 3.5rem !important;
      padding-left: 1.75rem !important;
      padding-right: 1.75rem !important;
      margin: 0 auto !important;
    }
    header[data-testid="stHeader"] {
      background: rgba(248,251,255,.80) !important;
      backdrop-filter: blur(12px);
      -webkit-backdrop-filter: blur(12px);
      height: 3.2rem !important;
    }
    .st-key-floating-topbar {
      width: 100%;
      box-sizing: border-box;
      background: rgba(255,255,255,.90);
      backdrop-filter: blur(14px);
      -webkit-backdrop-filter: blur(14px);
      border: 1px solid rgba(219,231,245,.95);
      border-radius: 18px;
      padding: 8px 14px !important;
      box-shadow: 0 10px 28px rgba(15,23,42,.06);
      animation: fade-slide-up .32s ease both;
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
    .st-key-floating-topbar [data-testid="stPopover"] > button {
      border-radius: 999px !important;
      border: 1px solid #dbe4f0 !important;
      background: #ffffff !important;
      color: #0f172a !important;
      font-weight: 650 !important;
      min-height: 42px !important;
      padding: 6px 14px !important;
      box-shadow: 0 2px 8px rgba(15,23,42,.05) !important;
      transition: border-color .18s ease, box-shadow .18s ease, transform .18s ease !important;
    }
    .st-key-floating-topbar [data-testid="stPopover"] > button:hover {
      border-color: #7dd3fc !important;
      box-shadow: 0 6px 16px rgba(2,132,199,.14) !important;
      transform: translateY(-1px) !important;
    }
    .profile-badge { height:42px; display:flex; align-items:center; justify-content:flex-end; gap:10px; white-space:nowrap; overflow:hidden; }
    .avatar-circle { width:36px; height:36px; min-width:36px; border-radius:50%; background:var(--navy-grad); color:#fff; display:inline-flex; align-items:center; justify-content:center; font-size:13px; font-weight:700; box-shadow:0 4px 12px rgba(11,31,58,.28); }
    .user-name { color:#1e293b; font-size:14px; font-weight:600; overflow:hidden; text-overflow:ellipsis; }
    .market-strip {
      display:grid;
      grid-template-columns:repeat(auto-fit,minmax(170px,1fr));
      gap:12px;
      margin:8px 0 0;
      width:100%;
      box-sizing:border-box;
    }
    .market-quote {
      min-width: 0;
      box-sizing: border-box;
      overflow: hidden;
      background: rgba(255,255,255,.96);
      border: 1px solid rgba(219,231,245,.95);
      border-top: 3px solid #0284c7;
      border-radius: 16px;
      padding: 13px 15px;
      box-shadow: var(--float-shadow);
      animation: fade-slide-up .44s ease both;
      transition: transform .22s ease, box-shadow .22s ease, border-color .22s ease;
    }
    .market-quote:hover {
      transform: translateY(-4px);
      box-shadow: var(--float-shadow-hover);
      border-color: #93c5fd;
    }
    .market-quote.positive-card { border-top-color: #16a34a; }
    .market-quote.negative-card { border-top-color: #dc2626; }
    .market-quote-label { color:#64748b; font-size:11.5px; font-weight:700; letter-spacing:.03em; }
    .market-quote-value { color:#0f172a; font-size:clamp(18px, 1.8vw, 22px); font-weight:800; margin-top:3px; line-height:1.15; word-break:break-word; }
    .market-quote-change { font-size:12px; font-weight:700; margin-top:3px; animation: badge-pop .35s ease both; }
    .market-quote-date { color:#64748b; font-size:10.5px; margin-top:3px; }
    .market-positive { color:#15803d; }
    .market-negative { color:#b91c1c; }
    .market-neutral { color:#64748b; }
    .market-note { color:#64748b; font-size:11.5px; margin-top:8px; margin-bottom:4px; word-wrap:break-word; }
    .portfolio-card { background:#fff;border:1px solid #e5eaf2;border-radius:16px;padding:22px 24px;box-shadow:var(--float-shadow);margin-top:10px;animation:fade-slide-up .42s ease both; }
    .kpi-strip { display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px;margin-top:16px; }
    .kpi-pill { background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;padding:12px 16px; }
    .kpi-label { font-size:12px;color:#64748b;font-weight:500; }
    .kpi-val { font-size:20px;font-weight:800;color:#0f172a;margin-top:2px; }
    .kpi-gain { font-size:20px;font-weight:800;color:#16a34a;margin-top:2px; }
    .sync-banner { background:#eaf7ee;border:1px solid #cbead5;border-radius:12px;padding:13px 18px;display:flex;align-items:center;justify-content:space-between;margin-top:14px; }
    .sync-text { color:#15803d;font-weight:600;font-size:14px;display:flex;align-items:center;gap:10px; }
    .check-badge { background:#16a34a;color:white;border-radius:50%;width:22px;height:22px;display:inline-flex;align-items:center;justify-content:center;font-size:12px; }
    .ai-signal-card {
      background:#fff;
      border:1px solid #e2e8f0;
      border-radius:16px;
      padding:16px 18px;
      box-shadow:var(--float-shadow);
      height:100%;
      animation:fade-slide-up .42s ease both;
      transition:transform .22s ease, box-shadow .22s ease, border-color .22s ease;
    }
    .ai-signal-card:hover { transform:translateY(-3px); box-shadow:var(--float-shadow-hover); border-color:#93c5fd; }
    .tag-buy { background:#dcfce7;color:#15803d;padding:3px 10px;border-radius:999px;font-size:11px;font-weight:700;white-space:nowrap;animation:badge-pop .32s ease both; }
    .tag-sell { background:#fee2e2;color:#b91c1c;padding:3px 10px;border-radius:999px;font-size:11px;font-weight:700;white-space:nowrap;animation:badge-pop .32s ease both; }
    .tag-hold { background:#dbeafe;color:#1d4ed8;padding:3px 10px;border-radius:999px;font-size:11px;font-weight:700;white-space:nowrap;animation:badge-pop .32s ease both; }
    .tag-risk-low { background:#dcfce7;color:#166534;padding:3px 10px;border-radius:999px;font-size:11px;font-weight:700;white-space:nowrap; }
    .tag-risk-mod { background:#fef3c7;color:#92400e;padding:3px 10px;border-radius:999px;font-size:11px;font-weight:700;white-space:nowrap; }
    .tag-risk-high { background:#fee2e2;color:#b91c1c;padding:3px 10px;border-radius:999px;font-size:11px;font-weight:700;white-space:nowrap; }

    /* Market Analysis prominent tab cards (Stocks vs Mutual Funds) */
    .st-key-mi_tab_cards [data-testid="stButton"] button {
      position: relative;
      overflow: hidden;
      min-height: 82px !important;
      border-radius: 18px !important;
      padding: 16px 22px !important;
      font-size: 18px !important;
      font-weight: 800 !important;
      letter-spacing: -.015em !important;
      justify-content: flex-start !important;
      text-align: left !important;
      transition: transform .22s cubic-bezier(.22,1,.36,1), box-shadow .22s ease, border-color .22s ease !important;
    }
    .st-key-mi_tab_cards [data-testid="stButton"] button p {
      font-size: 18px !important;
      font-weight: 800 !important;
      margin: 0 !important;
    }
    .st-key-mi_tab_cards [data-testid="stButton"] button[kind="primary"] {
      background: var(--navy-grad) !important;
      color: #ffffff !important;
      border: 1px solid rgba(14,165,233,.45) !important;
      box-shadow: 0 14px 30px rgba(11,31,58,.24), 0 0 0 1px rgba(56,189,248,.16) !important;
    }
    .st-key-mi_tab_cards [data-testid="stButton"] button[kind="primary"]::after {
      content: "";
      position: absolute;
      inset: 0;
      background: linear-gradient(110deg, transparent 30%, rgba(255,255,255,.16) 50%, transparent 70%);
      animation: shimmer-sweep 4.5s ease-in-out infinite;
      pointer-events: none;
    }
    .st-key-mi_tab_cards [data-testid="stButton"] button[kind="secondary"] {
      background: rgba(255,255,255,.97) !important;
      color: #0f172a !important;
      border: 1px solid #dbe4f0 !important;
      box-shadow: 0 8px 20px rgba(15,23,42,.05) !important;
    }
    .st-key-mi_tab_cards [data-testid="stButton"] button:hover {
      transform: translateY(-3px) !important;
      box-shadow: var(--float-shadow-hover) !important;
      border-color: #38bdf8 !important;
    }

    /* Section headers & overview tiles */
    .sa-section-title {
      font-size: 20px;
      font-weight: 800;
      color: #0f172a;
      letter-spacing: -.02em;
      margin: 14px 0 4px;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .sa-section-sub {
      font-size: 13px;
      color: #64748b;
      margin: 0 0 12px;
      line-height: 1.45;
    }
    .sa-overview-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
      gap: 12px;
      margin: 8px 0 16px;
    }
    .sa-overview-tile {
      min-width: 0;
      background: rgba(255,255,255,.94);
      border: 1px solid #e2e8f0;
      border-radius: 16px;
      padding: 15px 18px;
      box-shadow: 0 6px 18px rgba(15,23,42,.04);
      animation: fade-slide-up .4s ease both;
      transition: transform .2s ease, border-color .2s ease, box-shadow .2s ease;
    }
    .sa-overview-tile:hover {
      transform: translateY(-2px);
      border-color: #bae6fd;
      box-shadow: var(--float-shadow-hover);
    }
    .sa-overview-kicker { font-size: 11.5px; color: #64748b; font-weight: 600; }
    .sa-overview-heading { font-size: 18px; color: #0f172a; font-weight: 800; margin-top: 2px; }
    .sa-overview-meta { font-size: 12px; color: #475569; margin-top: 2px; }

    /* Top 10 Stock cards & Mutual Fund cards */
    .sa-stock-card, .sa-mf-card {
      min-width: 0;
      box-sizing: border-box;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 18px;
      padding: 16px 18px;
      box-shadow: var(--float-shadow);
      margin-bottom: 8px;
      animation: fade-slide-up .44s ease both;
      transition: transform .22s cubic-bezier(.22,1,.36,1), box-shadow .22s ease, border-color .22s ease;
    }
    @media (min-width:701px) {
      .sa-stock-card, .sa-mf-card { min-height: 238px; }
    }
    .sa-stock-card:hover, .sa-mf-card:hover {
      transform: translateY(-4px);
      box-shadow: var(--float-shadow-hover);
      border-color: #7dd3fc;
    }
    .sa-card-head { display:flex; align-items:flex-start; justify-content:space-between; gap:10px; flex-wrap:wrap; }
    .sa-brand-row { display:flex; align-items:center; gap:11px; min-width:0; flex:1 1 170px; }
    .sa-logo { width:42px; height:42px; min-width:42px; border-radius:12px; display:inline-flex; align-items:center; justify-content:center; box-shadow:0 4px 10px rgba(15,23,42,.10); }
    .sa-company { font-size:14.5px; font-weight:800; color:#0f172a; line-height:1.25; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
    .sa-sym-line { font-size:11.5px; color:#64748b; margin-top:3px; display:flex; align-items:center; gap:6px; flex-wrap:wrap; }
    .sa-sector-chip { background:#f1f5f9; color:#334155; padding:2px 8px; border-radius:999px; font-size:10.5px; font-weight:600; }
    .sa-price-row { display:flex; align-items:baseline; justify-content:space-between; gap:8px; margin-top:12px; flex-wrap:wrap; }
    .sa-price { font-size:clamp(18px, 1.8vw, 21px); font-weight:800; color:#0f172a; letter-spacing:-.02em; }
    .pct-pill { display:inline-flex; align-items:center; gap:3px; padding:3px 9px; border-radius:999px; font-size:11.5px; font-weight:700; white-space:nowrap; animation:badge-pop .32s ease both; }
    .pct-pill-up { background:#dcfce7; color:#15803d; }
    .pct-pill-down { background:#fee2e2; color:#b91c1c; }
    .pct-pill-flat { background:#f1f5f9; color:#475569; }
    .sa-kpi-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(98px,1fr)); gap:8px; margin-top:12px; padding-top:10px; border-top:1px solid #f1f5f9; font-size:11.5px; }
    .sa-kpi-item b { display:block; color:#0f172a; font-size:12.5px; font-weight:700; margin-top:1px; word-break:break-word; }
    .sa-kpi-item span { color:#64748b; font-size:10.5px; }
    .sa-why { font-size:11.5px; color:#475569; margin-top:9px; line-height:1.4; }

    /* 12 Sector-wise Top 5 cards */
    .sa-sector-header {
      min-width: 0;
      box-sizing: border-box;
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 16px;
      padding: 15px 17px;
      box-shadow: 0 6px 18px rgba(15,23,42,.05);
      margin-bottom: 6px;
      animation: fade-slide-up .42s ease both;
      transition: transform .22s ease, box-shadow .22s ease, border-color .22s ease;
    }
    .sa-sector-header:hover {
      transform: translateY(-2px);
      box-shadow: var(--float-shadow-hover);
      border-color: #93c5fd;
    }
    .sa-sector-hero {
      background: linear-gradient(135deg, #ffffff 0%, #f8fbff 100%);
      border: 1px solid #dbe7f5;
      border-radius: 18px;
      padding: 18px 22px;
      margin: 10px 0 14px;
      box-shadow: var(--float-shadow);
      animation: fade-slide-up .35s ease both;
    }
    .sa-sector-top { display:flex; align-items:center; justify-content:space-between; gap:8px; flex-wrap:wrap; }
    .sa-sector-title { display:flex; align-items:center; gap:9px; font-size:15.5px; font-weight:800; color:#0f172a; min-width:0; }
    .sa-sector-icon { width:34px; height:34px; min-width:34px; border-radius:10px; display:inline-flex; align-items:center; justify-content:center; font-size:17px; }
    .sa-sector-meta { font-size:12px; color:#64748b; margin-top:5px; }
    .sa-sector-stock-row {
      display:flex; align-items:center; justify-content:space-between; gap:8px;
      padding:8px 10px;
      border-radius:11px;
      background:#f8fafc;
      border:1px solid #eef2f7;
      margin-bottom:6px;
      transition: background-color .16s ease, border-color .16s ease;
    }
    .sa-sector-stock-row:hover { background:#f0f9ff; border-color:#bae6fd; }
    .sa-sector-stock-left { min-width:0; flex:1 1 auto; }
    .sa-sector-stock-name { font-size:12.5px; font-weight:700; color:#0f172a; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
    .sa-sector-stock-reason { font-size:11px; color:#64748b; line-height:1.3; margin-top:1px; }
    .sa-sector-stock-right { text-align:right; flex-shrink:0; }
    .sa-sector-stock-price { font-size:12.5px; font-weight:700; color:#0f172a; }

    /* Clean empty state card (Virtual Portfolio) */
    .sa-empty-state {
      background: linear-gradient(145deg, #ffffff 0%, #f0f9ff 100%);
      border: 1.5px dashed #bae6fd;
      border-radius: 22px;
      padding: 38px 28px;
      text-align: center;
      margin: 14px 0 18px;
      box-shadow: var(--float-shadow);
      animation: fade-slide-up .45s ease both;
    }
    .sa-empty-icon {
      width: 60px; height: 60px; margin: 0 auto 14px;
      border-radius: 18px;
      background: var(--navy-grad);
      color: #fff;
      display: flex; align-items: center; justify-content: center;
      font-size: 28px;
      box-shadow: 0 10px 24px rgba(11,31,58,.22);
      animation: float-orb 5s ease-in-out infinite;
    }
    .sa-empty-title { font-size: 20px; font-weight: 800; color: #0f172a; margin-bottom: 6px; }
    .sa-empty-desc { font-size: 13.5px; color: #475569; max-width: 520px; margin: 0 auto; line-height: 1.5; }

    /* Mobile "Desktop site" mode (~980px) & tablet ergonomics */
    @media (max-width:1100px) {
      section[data-testid="stSidebar"][aria-expanded="true"] {
        min-width: 220px !important;
        max-width: 245px !important;
      }
      [data-testid="stMainBlockContainer"], .block-container {
        padding-left: 1rem !important;
        padding-right: 1rem !important;
      }
      .hero { padding: 18px 20px; }
      .sa-stock-card, .sa-mf-card, .sa-sector-header { padding: 14px 15px; }
      .st-key-mi_tab_cards [data-testid="stButton"] button {
        min-height: 70px !important;
        padding: 13px 16px !important;
      }
      .st-key-mi_tab_cards [data-testid="stButton"] button p { font-size: 16px !important; }
      [data-testid="stMetric"] { padding: 13px 14px; min-height: 112px; }
    }
    @media (hover: none) and (pointer: coarse) {
      [data-testid="stButton"] button { min-height: 44px; }
      .sa-stock-card:hover, .sa-mf-card:hover, .sa-sector-header:hover,
      .market-quote:hover, .hero:hover, .sa-overview-tile:hover,
      [data-testid="stMetric"]:hover, .ai-signal-card:hover {
        transform: none !important;
      }
      .sa-motif { display: none; }
    }
    @media (max-width:700px) {
      [data-testid="stMainBlockContainer"], .block-container {
        padding: 3.7rem 12px 2.5rem 12px !important;
      }
      section[data-testid="stSidebar"][aria-expanded="true"] {
        width: 18rem !important;
        max-width: 82vw !important;
      }
      .st-key-floating-topbar { padding: 10px 12px 14px !important; }
      .profile-badge { height: auto !important; min-height: 40px; padding: 2px 0; justify-content: flex-start !important; }
      .status-pill { border-radius: 14px; font-size: .73rem; padding: 5px 10px; }
      .command-header { align-items:flex-start; }
      .command-title { font-size:22px; }
      .market-strip { grid-template-columns:1fr; }
      .sa-overview-grid { grid-template-columns:1fr; }
      .sa-kpi-grid { grid-template-columns:repeat(2,minmax(0,1fr)); }
      .st-key-mi_tab_cards [data-testid="stButton"] button { min-height:66px !important; padding:12px 16px !important; }
      .st-key-mi_tab_cards [data-testid="stButton"] button p { font-size:16px !important; }
      [data-testid="stMetric"] { border-radius:12px; padding:12px 14px; min-height:108px; }
      [data-testid="stMetricValue"] { font-size:22px; }
      .stTabs [data-baseweb="tab"] { padding:8px 10px; font-size:13px; }
      [data-testid="stColumn"] { width:100% !important; flex:1 1 100% !important; }
      .sa-motif { display:none; }
    }
    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after {
        animation: none !important;
        transition: none !important;
      }
    }
    </style>
    <div class="sa-ambient-bg" aria-hidden="true">
      <div class="sa-orb sa-orb-1"></div>
      <div class="sa-orb sa-orb-2"></div>
      <svg class="sa-motif sa-motif-chart" viewBox="0 0 180 100" fill="none" stroke="currentColor" stroke-width="2.5">
        <polyline points="8,82 38,60 66,70 102,38 134,48 172,16" stroke-linecap="round" stroke-linejoin="round"/>
        <circle cx="102" cy="38" r="4" fill="currentColor"/>
        <circle cx="172" cy="16" r="4" fill="currentColor"/>
      </svg>
      <svg class="sa-motif sa-motif-candles" viewBox="0 0 160 110" fill="none" stroke="currentColor" stroke-width="2">
        <line x1="25" y1="22" x2="25" y2="88"/><rect x="17" y="40" width="16" height="32" rx="3" fill="currentColor" fill-opacity=".28"/>
        <line x1="60" y1="15" x2="60" y2="76"/><rect x="52" y="28" width="16" height="28" rx="3" fill="currentColor" fill-opacity=".18"/>
        <line x1="95" y1="30" x2="95" y2="92"/><rect x="87" y="45" width="16" height="30" rx="3" fill="currentColor" fill-opacity=".3"/>
        <line x1="130" y1="10" x2="130" y2="68"/><rect x="122" y="22" width="16" height="26" rx="3" fill="currentColor" fill-opacity=".22"/>
      </svg>
      <svg class="sa-motif sa-motif-wave" viewBox="0 0 170 70" fill="none" stroke="currentColor" stroke-width="2.2">
        <path d="M5,48 C35,12 65,64 95,30 C125,0 145,42 165,20" stroke-linecap="round"/>
      </svg>
    </div>
    """, unsafe_allow_html=True)

    def _submit_global_search() -> None:
        query = st.session_state.get("global_market_search", "").strip()
        if query:
            st.session_state["screener_search"] = query
            st.session_state["mi_active_tab"] = "Stocks"
            st.session_state["active_nav"] = "Market Intelligence"

    now = datetime.now(IST)
    display_name = st.session_state.get("full_name", st.session_state.get("username", "Investor"))
    escaped_display_name = escape(display_name)
    avatar_initials = "".join(part[0] for part in display_name.split()[:2]).upper() or "SA"
    with st.container(key="floating-topbar"):
        top_col1, top_col2 = st.columns([3.0, 1.8], vertical_alignment="center")
        with top_col1:
            st.text_input(
                "Search",
                placeholder="🔍  Search a stock or ETF symbol...",
                label_visibility="collapsed",
                key="global_market_search",
                on_change=_submit_global_search,
            )
        with top_col2:
            short_display = display_name.split()[0] if display_name.strip() else "Account"
            username_text = str(st.session_state.get("username", ""))
            risk_text = str(st.session_state.get("risk_profile", "MODERATE")).title()
            with st.popover(f":material/account_circle:  {short_display}", width="stretch"):
                st.markdown(
                    f"""
                    <div style="display:flex;align-items:center;gap:10px;padding:2px 0 10px;border-bottom:1px solid #e2e8f0;margin-bottom:8px">
                      <div class="avatar-circle" style="width:36px;height:36px;min-width:36px;font-size:13px">{escape(avatar_initials)}</div>
                      <div style="min-width:0">
                        <div style="font-size:14px;font-weight:700;color:#0f172a;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{escaped_display_name}</div>
                        <div style="font-size:11.5px;color:#64748b">@{escape(username_text)} · {escape(risk_text)}</div>
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if st.button(":material/person:  My Profile", key="topbar_menu_profile", width="stretch"):
                    _open_profile_dialog()
                if st.button(":material/settings:  Settings", key="topbar_menu_settings", width="stretch"):
                    st.session_state["active_nav"] = "Settings"
                    st.rerun()
                st.divider()
                if st.button(":material/logout:  Logout", key="topbar_menu_logout", type="secondary", width="stretch"):
                    _open_logout_confirmation_dialog(stockagent_db)

    st.markdown(f"""
    <div class="hero">
      <h1 style="color:#0f172a;font-size:28px;letter-spacing:-.6px">Stock<span style="color:#0284c7">Agent</span></h1>
      <p style="color:#475569;font-size:13.5px;font-weight:600">Your Market. Your Intelligence. Your Edge.</p>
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
        if st.button(":material/logout: Sign out", key="sidebar_sign_out", width="stretch"):
            _open_logout_confirmation_dialog(stockagent_db)

    return st.session_state.active_nav
