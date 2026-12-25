"""Persistent browser-cookie + server-side PostgreSQL session helpers for StockAgent.

Security notes:
- Only opaque 256-bit random tokens (`secrets.token_urlsafe(32)`) are stored in the
  `sa_session` cookie; PostgreSQL stores only the SHA-256 hex digest.
- No tokens are placed in `localStorage`, `sessionStorage`, or URL query parameters.
- Because Streamlit Community Cloud does not expose raw HTTP `Set-Cookie` headers to
  application Python code, the browser cookie sets `SameSite=Lax; Path=/` plus
  `Secure` on HTTPS, and cannot set `HttpOnly` from JavaScript.
"""
from __future__ import annotations

import logging
import re

import streamlit as st
import streamlit.components.v1 as components

SESSION_COOKIE_NAME = "sa_session"
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")

_USER_SESSION_KEYS = (
    "user_id",
    "authenticated",
    "username",
    "full_name",
    "risk_profile",
    "user_role",
    "user_created_at",
    "user_last_login_at",
    "session_id",
    "session_expires_at",
    "_sa_session_token",
    "active_nav",
    "mi_active_tab",
    "selected_sector",
    "sector_analysis_cache",
    "sector_analysis_timestamps",
    "sector_basket_quotes",
    "sector_basket_updated_at",
    "sector_trends_df",
    "top10_stocks_df",
    "top10_stocks_updated_at",
    "top_funds_all_df",
    "top_funds_updated_at",
    "global_market_search",
    "screener_search",
    "screener_scan_result",
    "screener_scan_details",
    "portfolio_refresh_notice",
    "watchlist_notice",
    "settings_notice",
    "virtual_trade_notice",
    "virtual_price_notice",
    "virtual_fresh_quotes",
    "virtual_fresh_quotes_at",
    "virtual_last_auto_analysis",
    "virtual_transactions",
    "auth_sign_in_password",
    "auth_create_password",
    "auth_confirm_password",
)


def is_valid_token_format(value: str | None) -> bool:
    return bool(value and _TOKEN_RE.fullmatch(str(value).strip()))


def read_session_cookie() -> str | None:
    """Safely read the opaque session cookie from Streamlit's request context."""
    try:
        raw = st.context.cookies.get(SESSION_COOKIE_NAME)
    except Exception:
        return None
    if not raw:
        return None
    token = str(raw).strip()
    return token if is_valid_token_format(token) else None


def client_user_agent() -> str:
    try:
        headers = st.context.headers
        return str(headers.get("User-Agent") or headers.get("user-agent") or "")[:500]
    except Exception:
        return ""


def client_ip_address() -> str:
    try:
        ip = getattr(st.context, "ip_address", None)
        if ip:
            return str(ip).strip()[:64]
        headers = st.context.headers
        forwarded = headers.get("X-Forwarded-For") or headers.get("x-forwarded-for") or ""
        if forwarded:
            return str(forwarded).split(",")[0].strip()[:64]
    except Exception:
        pass
    return ""


def queue_set_session_cookie(raw_token: str, max_age_seconds: int) -> None:
    if not is_valid_token_format(raw_token):
        return
    bounded_age = max(60, min(30 * 86400, int(max_age_seconds)))
    st.session_state["_sa_pending_cookie"] = ("set", raw_token, bounded_age)
    st.session_state["_sa_session_token"] = raw_token


def queue_clear_session_cookie() -> None:
    st.session_state["_sa_pending_cookie"] = ("clear", "", 0)
    st.session_state.pop("_sa_session_token", None)


def flush_pending_cookie() -> None:
    """Emit a zero-height script to persist or clear the SameSite=Lax cookie on the rendered page."""
    pending = st.session_state.pop("_sa_pending_cookie", None)
    if not pending:
        return
    action, token, max_age = pending
    if action == "set":
        if not is_valid_token_format(token):
            return
        age = max(60, min(30 * 86400, int(max_age)))
        script = f"""
        <script>
        (function() {{
          try {{
            var doc = (window.parent && window.parent.document) ? window.parent.document : document;
            var loc = (window.parent && window.parent.location) ? window.parent.location : window.location;
            var sec = (loc && loc.protocol === "https:") ? "; Secure" : "";
            doc.cookie = "{SESSION_COOKIE_NAME}={token}; Path=/; Max-Age={age}; SameSite=Lax" + sec;
          }} catch (e) {{}}
        }})();
        </script>
        """
    else:
        script = f"""
        <script>
        (function() {{
          try {{
            var doc = (window.parent && window.parent.document) ? window.parent.document : document;
            var loc = (window.parent && window.parent.location) ? window.parent.location : window.location;
            var sec = (loc && loc.protocol === "https:") ? "; Secure" : "";
            doc.cookie = "{SESSION_COOKIE_NAME}=; Path=/; Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT; SameSite=Lax" + sec;
          }} catch (e) {{}}
        }})();
        </script>
        """
    try:
        components.html(script, height=0, width=0)
    except Exception:
        logging.debug("Could not emit session cookie helper script.")


def clear_auth_session_state() -> None:
    for key in _USER_SESSION_KEYS:
        st.session_state.pop(key, None)


def apply_authenticated_profile(
    user_id: str,
    profile: dict,
    *,
    session_id: str | None = None,
    expires_at=None,
) -> None:
    st.session_state["user_id"] = user_id
    st.session_state["authenticated"] = True
    st.session_state["username"] = profile["username"]
    st.session_state["full_name"] = profile["full_name"]
    st.session_state["risk_profile"] = profile.get("risk_profile", "MODERATE")
    st.session_state["user_role"] = profile.get("role", "USER")
    st.session_state["user_created_at"] = profile.get("created_at")
    st.session_state["user_last_login_at"] = profile.get("last_login_at")
    if session_id:
        st.session_state["session_id"] = session_id
    if expires_at is not None:
        st.session_state["session_expires_at"] = expires_at


def perform_logout(stockagent_db, *, revoke_all: bool = False) -> None:
    """Revoke server-side session(s), clear client state, remove cookie, and rerun."""
    raw_token = st.session_state.get("_sa_session_token") or read_session_cookie()
    current_user_id = st.session_state.get("user_id")
    if stockagent_db and stockagent_db.database_url():
        try:
            if revoke_all and current_user_id and hasattr(stockagent_db, "revoke_all_user_sessions"):
                stockagent_db.revoke_all_user_sessions(current_user_id)
            elif raw_token and hasattr(stockagent_db, "revoke_user_session"):
                stockagent_db.revoke_user_session(raw_token)
        except Exception:
            logging.warning("Could not revoke server-side session during logout.")
    clear_auth_session_state()
    queue_clear_session_cookie()
    st.session_state["_sa_just_logged_out"] = True
    st.rerun()
