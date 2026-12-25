import base64
import logging
import re
from pathlib import Path

import streamlit as st

from .session import (
    apply_authenticated_profile,
    client_ip_address,
    client_user_agent,
    flush_pending_cookie,
    queue_set_session_cookie,
)


def _activate_user(stockagent_db, user_id: str) -> None:
    stockagent_db.touch_login(user_id)
    profile = stockagent_db.get_user_profile(user_id)
    if not profile:
        raise RuntimeError("The account could not be loaded after authentication.")
    session_id = None
    expires_at = None
    if hasattr(stockagent_db, "create_user_session"):
        session_info = stockagent_db.create_user_session(user_id, client_user_agent())
        session_id = session_info["session_id"]
        expires_at = session_info["expires_at"]
        queue_set_session_cookie(session_info["token"], session_info["max_age_seconds"])
    apply_authenticated_profile(
        user_id,
        profile,
        session_id=session_id,
        expires_at=expires_at,
    )
    st.session_state["active_nav"] = "Dashboard"
    for transient_key in (
        "virtual_transactions",
        "virtual_fresh_quotes",
        "virtual_fresh_quotes_at",
        "virtual_price_notice",
        "screener_scan_result",
        "screener_scan_details",
        "portfolio_refresh_notice",
        "virtual_trade_notice",
        "virtual_last_auto_analysis",
        "selected_sector",
        "sector_analysis_cache",
        "sector_analysis_timestamps",
        "auth_sign_in_password",
        "auth_create_password",
        "auth_confirm_password",
        "auth_notice",
        "auth_transient_error",
    ):
        st.session_state.pop(transient_key, None)
    st.rerun()


def render_authentication(stockagent_db) -> None:
    flush_pending_cookie()
    database_ready = bool(stockagent_db and stockagent_db.database_url())
    asset_path = Path(__file__).resolve().parents[1] / "static" / "login-illustration.svg"
    try:
        illustration = base64.b64encode(asset_path.read_bytes()).decode("ascii")
    except OSError:
        illustration = ""

    st.markdown("""
    <style>
    [data-testid="stSidebar"], header[data-testid="stHeader"],
    [data-testid="stToolbar"], footer { display: none !important; }
    .stApp {
        background: linear-gradient(135deg, #f0f7ff 0%, #f8fbff 55%, #eef5ff 100%);
    }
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
        padding: clamp(28px, 4.5vw, 68px) clamp(32px, 5vw, 76px) clamp(185px, 27vh, 250px);
        display: flex;
        flex-direction: column;
        color: #0f172a;
        background:
            radial-gradient(ellipse at 75% 30%, rgba(14,165,233,.12), transparent 42%),
            linear-gradient(135deg, #e0f2fe 0%, #f0f9ff 100%);
        border-right: 1px solid #dbeafe;
    }
    .auth-story::after {
        content: "";
        position: absolute;
        z-index: -1;
        inset: 0;
        background-image:
            linear-gradient(180deg, rgba(224,242,254,.15), transparent 45%, rgba(240,249,255,.7));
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
        margin-top: clamp(24px, 5vh, 64px);
    }
    .auth-story-copy h1 {
        color: #0f172a;
        font-size: clamp(34px, 4vw, 52px);
        line-height: 1.08;
        letter-spacing: -1.4px;
        margin: 0 0 18px;
    }
    .auth-story-copy p {
        max-width: 560px;
        color: #475569;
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
        color: #0f172a;
        font-size: 15px;
        font-weight: 550;
    }
    .auth-features li { display: flex; align-items: center; gap: 12px; }
    .auth-feature-icon {
        width: 24px;
        height: 24px;
        flex: 0 0 24px;
        color: #0284c7;
    }
    .auth-illustration {
        position: absolute;
        left: 0;
        bottom: 0;
        width: 100%;
        height: 30%;
        object-fit: contain;
        object-position: center bottom;
        opacity: .82;
        mix-blend-mode: multiply;
        pointer-events: none;
    }
    .st-key-auth-right {
        min-height: 100vh;
        box-sizing: border-box;
        display: flex;
        flex-direction: column;
        justify-content: center;
        padding: 28px clamp(24px, 6vw, 110px) !important;
        background: rgba(255,255,255,.94);
    }
    .auth-brand {
        color: #0f172a;
        font-size: 22px;
        margin-bottom: 24px;
    }
    .auth-brand .auth-logo-mark { width: 40px; height: 40px; flex-basis: 40px; }
    .auth-heading {
        color: #0f172a;
        font-size: 32px;
        font-weight: 750;
        letter-spacing: -.7px;
        margin: 0 0 8px;
    }
    .auth-subheading {
        color: #475569;
        font-size: 15px;
        margin: 0 0 20px;
    }
    .st-key-auth-right [role="tablist"] {
        display: flex;
        gap: 5px;
        padding: 5px;
        border-radius: 12px;
        background: #eff6ff;
        border-bottom: 0;
    }
    .st-key-auth-right [role="tab"] {
        flex: 1 1 50%;
        height: 42px;
        border-radius: 9px;
        color: #475569;
        font-weight: 650;
        justify-content: center;
    }
    .st-key-auth-right [role="tab"][aria-selected="true"] {
        color: #2563eb;
        background: #FFFFFF;
        box-shadow: 0 1px 4px rgba(15,23,42,.10);
    }
    .st-key-auth-right [role="tab"][aria-selected="true"] > :last-child {
        display: none;
    }
    .st-key-auth-right [data-testid="stForm"] {
        border: 0;
        padding: 18px 0 0;
        background: transparent;
        box-shadow: none;
    }
    .st-key-auth-right [data-testid="stTextInput"] label {
        color: #243B53;
        font-size: 13px;
        font-weight: 650;
    }
    .st-key-auth-right [data-testid="stTextInput"] input {
        min-height: 46px;
        border: 1px solid #bfdbfe;
        border-radius: 10px;
        background: #FFFFFF;
    }
    .st-key-auth-right [data-testid="stTextInput"] input:focus {
        border-color: #0284c7;
        box-shadow: 0 0 0 3px rgba(14,165,233,.14);
    }
    .st-key-auth-right [data-testid="stFormSubmitButton"] button {
        min-height: 48px;
        border: 0;
        border-radius: 10px;
        color: #FFFFFF;
        background: #2563eb;
        font-weight: 700;
        box-shadow: 0 8px 20px rgba(14,165,233,.20);
        transition: transform .18s ease, box-shadow .18s ease, background-color .18s ease;
    }
    .st-key-auth-right [data-testid="stFormSubmitButton"] button:disabled {
        background: #cbd5e1 !important;
        color: #475569 !important;
        box-shadow: none !important;
        cursor: not-allowed !important;
        opacity: .85 !important;
        transform: none !important;
    }
    .auth-story::before {
        content: "";
        position: absolute;
        z-index: -1;
        right: -70px;
        top: 12%;
        width: 260px;
        height: 260px;
        border-radius: 50%;
        background: radial-gradient(circle, rgba(14,165,233,.20), transparent 70%);
        animation: auth-float 7s ease-in-out infinite;
        pointer-events: none;
    }
    @keyframes auth-float {
        0%, 100% { transform: translateY(0px); }
        50% { transform: translateY(-14px); }
    }
    .st-key-auth-right [data-testid="stFormSubmitButton"] button:hover:not(:disabled) {
        color: #FFFFFF;
        background: #1d4ed8;
        transform: translateY(-2px);
        box-shadow: 0 12px 26px rgba(37,99,235,.28);
    }
    .st-key-auth-right [role="tab"] {
        transition: background-color .18s ease, color .18s ease, box-shadow .18s ease;
    }
    .auth-footer {
        color: #475569;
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
        .st-key-auth-right {
            padding: 38px 28px 48px !important;
        }
        .auth-brand { margin-bottom: 25px; }
        .auth-footer { white-space: normal; }
    }
    @media (prefers-reduced-motion: reduce) {
        *, *::before, *::after {
            animation: none !important;
            transition: none !important;
        }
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
        auth_notice = st.session_state.pop("auth_notice", None)
        if auth_notice:
            st.info(auth_notice)
        auth_transient = st.session_state.pop("auth_transient_error", None)
        if auth_transient:
            st.warning(auth_transient)
        if not database_ready:
            if st.session_state.get("database_status") == "PostgreSQL not configured":
                st.error("Sign-in and account creation require PostgreSQL. Configure DATABASE_URL to continue.")
            else:
                st.error("The PostgreSQL sign-in service is unavailable. Check the database driver and connection, then reload.")

        client_ip = client_ip_address()
        sign_in_tab, create_account_tab = st.tabs(["Sign In", "Create Account"])
        with sign_in_tab:
            with st.form("auth_sign_in_form", clear_on_submit=True):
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
                    rate_limited = (
                        hasattr(stockagent_db, "is_auth_rate_limited")
                        and stockagent_db.is_auth_rate_limited(sign_in_username, client_ip)
                    )
                    if rate_limited:
                        st.error("Too many failed sign-in attempts. Please wait 15 minutes and try again.")
                    else:
                        user_id = stockagent_db.authenticate_user(sign_in_username, sign_in_password)
                        if hasattr(stockagent_db, "record_auth_attempt"):
                            try:
                                stockagent_db.record_auth_attempt(
                                    sign_in_username, client_ip, succeeded=bool(user_id), action="LOGIN"
                                )
                            except Exception:
                                logging.warning("Could not record auth rate-limit event.")
                        if user_id:
                            _activate_user(stockagent_db, user_id)
                        else:
                            st.error("Username or password is incorrect.")
                except Exception:
                    logging.exception("StockAgent sign-in failed")
                    st.error("Sign-in could not be completed. Check the database service and try again.")

        with create_account_tab:
            with st.form("auth_create_account_form", clear_on_submit=True):
                full_name = st.text_input("Full name", key="auth_create_full_name", max_chars=150)
                create_username = st.text_input(
                    "Username", key="auth_create_username", max_chars=32
                )
                create_password = st.text_input(
                    "Password",
                    type="password",
                    key="auth_create_password",
                    help="Use at least 12 characters (max 72 bytes).",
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
                        reg_limited = (
                            hasattr(stockagent_db, "is_registration_rate_limited")
                            and stockagent_db.is_registration_rate_limited(client_ip)
                        )
                        if reg_limited:
                            st.error("Too many account creation attempts. Please wait and try again later.")
                        else:
                            user_id = stockagent_db.register_user(
                                create_username, full_name, create_password
                            )
                            if hasattr(stockagent_db, "record_auth_attempt"):
                                try:
                                    stockagent_db.record_auth_attempt(
                                        create_username, client_ip, succeeded=True, action="REGISTER"
                                    )
                                except Exception:
                                    logging.warning("Could not record registration rate-limit event.")
                            _activate_user(stockagent_db, user_id)
                    except ValueError as exc:
                        st.error(str(exc))
                    except Exception:
                        logging.exception("StockAgent account creation failed")
                        st.error("Account creation could not be completed. Check the database service and try again.")

        st.markdown(
            '<p class="auth-footer">STOCKAGENT COMMAND CENTRE • ISOLATED MULTI-USER TELEMETRY</p>',
            unsafe_allow_html=True,
        )
