from __future__ import annotations

import hashlib
import logging
import os
from datetime import datetime
from html import escape

import pandas as pd
import streamlit as st

from market_data import (
    COMPANY_DISPLAY_NAMES,
    CURATED_MUTUAL_FUND_TARGETS,
    CURATED_TOP_STOCK_UNIVERSE,
    SECTOR_BASKETS,
    _filter_universe,
    enrich_stock_recommendations,
    rank_top_mutual_funds,
)
from .constants import IST
from .data import (
    analyse,
    etf_universe,
    mutual_fund_list,
    mutual_fund_nav,
    nse_universe,
    quick_quote_table,
    sector_index_performance,
    stock_candles,
    stock_market_caps,
)

_SECTOR_EMOJIS = {
    "Energy & Power": "⚡",
    "PSU": "🏛️",
    "Defence": "🛡️",
    "Banking & Financial Services": "🏦",
    "IT & Technology": "💻",
    "Infrastructure": "🏗️",
    "Railway": "🚆",
    "Automobile & EV": "🚗",
    "Healthcare & Pharmaceuticals": "🩺",
    "FMCG": "🛒",
    "Metal & Mining": "⛏️",
    "Renewable Energy": "🌿",
}

_AVATAR_PALETTES = (
    ("#0b1f3a", "#0284c7"),
    ("#1e3a8a", "#3b82f6"),
    ("#065f46", "#10b981"),
    ("#4338ca", "#6366f1"),
    ("#0f766e", "#14b8a6"),
    ("#9a3412", "#f97316"),
    ("#6d28d9", "#a855f7"),
    ("#1d4ed8", "#0ea5e9"),
)


def _monogram_svg(symbol: str) -> str:
    clean = "".join(ch for ch in str(symbol).upper() if ch.isalnum())[:3] or "SA"
    idx = int(hashlib.sha256(clean.encode("utf-8")).hexdigest()[:4], 16) % len(_AVATAR_PALETTES)
    c1, c2 = _AVATAR_PALETTES[idx]
    font_size = "13" if len(clean) == 3 else "15"
    return (
        f'<div class="sa-logo" style="background:linear-gradient(135deg,{c1},{c2})">'
        f'<svg viewBox="0 0 42 42" width="42" height="42" aria-hidden="true">'
        f'<text x="21" y="26" text-anchor="middle" fill="#ffffff" '
        f'font-family="system-ui,-apple-system,sans-serif" font-weight="800" '
        f'font-size="{font_size}">{escape(clean)}</text></svg></div>'
    )


def _pct_pill_html(value: float | None, prefix: str = "") -> str:
    if value is None or pd.isna(value):
        return '<span class="pct-pill pct-pill-flat">—</span>'
    num = float(value)
    if num > 0:
        return f'<span class="pct-pill pct-pill-up">▲ {prefix}{num:+.2f}%</span>'
    if num < 0:
        return f'<span class="pct-pill pct-pill-down">▼ {prefix}{num:+.2f}%</span>'
    return f'<span class="pct-pill pct-pill-flat">{prefix}{num:+.2f}%</span>'


def _risk_badge_html(risk: str) -> str:
    level = str(risk or "Moderate")
    if level == "Low":
        cls = "tag-risk-low"
    elif level == "High":
        cls = "tag-risk-high"
    else:
        cls = "tag-risk-mod"
    return f'<span class="{cls}">{escape(level)} risk</span>'


def _format_candlestick_frame(history: pd.DataFrame) -> pd.DataFrame:
    if history is None or history.empty:
        return pd.DataFrame()
    frame = history.copy()
    if isinstance(frame.columns, pd.MultiIndex):
        frame.columns = frame.columns.get_level_values(0)
    required = ["Open", "High", "Low", "Close"]
    if not set(required).issubset(frame.columns):
        return pd.DataFrame()
    ohlc = frame[required].apply(pd.to_numeric, errors="coerce").dropna()
    if ohlc.empty:
        return pd.DataFrame()
    ohlc = ohlc.reset_index()
    date_col = ohlc.columns[0]
    ohlc["DateLabel"] = pd.to_datetime(ohlc[date_col], errors="coerce").dt.strftime("%Y-%m-%d")
    return ohlc.dropna(subset=["DateLabel"])


def _nav_period_return(nav_data: pd.DataFrame, months: int) -> float | None:
    if nav_data.empty:
        return None
    latest_date = nav_data["date"].iloc[-1]
    latest_nav = float(nav_data["nav"].iloc[-1])
    target_date = latest_date - pd.DateOffset(months=months)
    earlier = nav_data[nav_data["date"] <= target_date]
    if earlier.empty:
        return None
    basis = float(earlier["nav"].iloc[-1])
    return (latest_nav / basis - 1) * 100 if basis > 0 else None


def _save_to_watchlist(stockagent_db, symbol: str, name: str, asset_type: str, notes: str = "", target_price: float | None = None) -> None:
    if stockagent_db and stockagent_db.database_url() and st.session_state.get("user_id"):
        try:
            stockagent_db.add_watchlist_item(
                st.session_state["user_id"],
                symbol,
                name or symbol,
                asset_type,
                notes=notes[:500] if notes else None,
                target_buy_price=target_price,
            )
            st.success(f"{symbol} saved to your watchlist.")
        except Exception:
            logging.exception("Could not save watchlist item")
            st.warning("Could not save watchlist item right now. Please try again shortly.")
    else:
        st.info("Configure DATABASE_URL to persist watchlists across sessions.")


@st.dialog("Stock details", width="large")
def _open_stock_details_dialog(record: dict, stockagent_db) -> None:
    sym = str(record.get("symbol", "")).upper()
    company = str(record.get("company_name") or COMPANY_DISPLAY_NAMES.get(sym, sym))
    sector = str(record.get("sector", "Diversified"))
    price = float(record.get("price") or 0.0)
    today_pct = record.get("today_pct")
    mcap = str(record.get("market_cap_display") or "N/A")

    st.markdown(
        f"""
        <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:10px">
          <div style="display:flex;align-items:center;gap:12px">
            {_monogram_svg(sym)}
            <div>
              <div style="font-size:20px;font-weight:800;color:#0f172a">{escape(company)}</div>
              <div style="font-size:12.5px;color:#64748b">{escape(sym)} · {escape(sector)} · Market cap: {escape(mcap)}</div>
            </div>
          </div>
          <div style="text-align:right">
            <div style="font-size:22px;font-weight:800;color:#0f172a">₹{price:,.2f}</div>
            {_pct_pill_html(today_pct)}
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Target (est.)", f"₹{float(record.get('target_price', price)):,.2f}", f"+{float(record.get('expected_upside_pct', 0)):.1f}%", border=True)
    m2.metric("Stop loss", f"₹{float(record.get('stop_loss', price)):,.2f}", f"-{float(record.get('risk_pct', 0)):.1f}%", delta_color="inverse", border=True)
    m3.metric("Confidence", f"{float(record.get('confidence_pct', 0)):.0f}%", str(record.get("signal", "Watch")), delta_color="off", border=True)
    m4.metric("Hold window", str(record.get("hold_days", "—")), f"R/R {float(record.get('risk_reward', 0)):.2f}:1", delta_color="off", border=True)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("RSI (14)", f"{float(record.get('rsi', 0)):.1f}")
    k2.metric("1M return", f"{float(record.get('return_1m_pct', record.get('month_pct', 0))):+.1f}%")
    k3.metric("6M return", f"{float(record.get('return_6m_pct', record.get('six_month_pct', 0))):+.1f}%")
    k4.metric("Volatility", f"{float(record.get('volatility_pct', 0)):.1f}%")

    st.info(f"**Why ranked:** {record.get('why_choose', 'Multi-factor technical evaluation.')}")

    try:
        history = stock_candles(sym, "6mo")
        frame = _format_candlestick_frame(history)
    except Exception:
        frame = pd.DataFrame()
    if not frame.empty:
        st.echarts_chart({
            "tooltip": {"trigger": "axis"},
            "dataZoom": [{"type": "inside"}, {"type": "slider"}],
            "xAxis": {"type": "category", "data": frame["DateLabel"].tolist()},
            "yAxis": {"scale": True},
            "series": [{
                "type": "candlestick",
                "name": sym,
                "data": frame[["Open", "Close", "Low", "High"]].round(2).values.tolist(),
            }],
        }, alt=f"Six-month candlestick chart for {sym}", height=320)
    else:
        st.caption(f"Six-month candlestick chart unavailable for {sym}.")

    st.caption(
        f"Data date: {record.get('date', 'N/A')} · Source: Yahoo Finance (delayed). "
        "Informational research only — not guaranteed returns or financial advice."
    )
    if st.button(f"🔖 Add {sym} to Watchlist", key=f"dlg_watch_{sym}", type="primary", width="stretch"):
        _save_to_watchlist(
            stockagent_db,
            sym,
            company,
            "STOCK",
            notes=f"Top 10 ({record.get('hold_days', '')}): {record.get('why_choose', '')}",
            target_price=price,
        )


@st.dialog("Sector Top 10 stocks", width="large")
def _open_sector_dialog(sector_name: str, quotes: dict, stockagent_db) -> None:
    meta = SECTOR_BASKETS[sector_name]
    emoji = _SECTOR_EMOJIS.get(sector_name, "📊")
    st.markdown(
        f"""
        <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px">
          <div class="sa-sector-icon" style="background:{meta['bg']};color:{meta['accent']}">{emoji}</div>
          <div>
            <div style="font-size:20px;font-weight:800;color:#0f172a">{escape(sector_name)}</div>
            <div style="font-size:12.5px;color:#64748b">Curated Top 10 NSE stocks · prices via Yahoo Finance (delayed)</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    rows_html = []
    symbols = []
    for sym, company_name, reason in meta["stocks"]:
        symbols.append(sym)
        q = quotes.get(sym) or {}
        price_str = f"₹{float(q['price']):,.2f}" if q.get("price") is not None else "Load prices"
        as_of = f" · {q['as_of']}" if q.get("as_of") else ""
        rows_html.append(
            f"""
            <div class="sa-sector-stock-row">
              <div class="sa-sector-stock-left">
                <div class="sa-sector-stock-name">{escape(company_name)} <span style="color:#64748b;font-weight:600">({escape(sym)})</span></div>
                <div class="sa-sector-stock-reason">{escape(reason)}{escape(as_of)}</div>
              </div>
              <div class="sa-sector-stock-right">
                <div class="sa-sector-stock-price">{escape(price_str)}</div>
                {_pct_pill_html(q.get("change_pct"))}
              </div>
            </div>
            """
        )
    st.markdown("".join(rows_html), unsafe_allow_html=True)

    pick = st.selectbox("Quick add to Watchlist", symbols, key=f"sec_dlg_pick_{sector_name}")
    if st.button(f"🔖 Add {pick} to Watchlist", key=f"sec_dlg_watch_{sector_name}", type="primary"):
        _save_to_watchlist(
            stockagent_db,
            pick,
            COMPANY_DISPLAY_NAMES.get(pick, pick),
            "STOCK",
            notes=f"Sector leader: {sector_name}",
            target_price=(quotes.get(pick) or {}).get("price"),
        )


@st.dialog("Mutual fund details", width="large")
def _open_fund_details_dialog(record: dict) -> None:
    code = str(record.get("Code", ""))
    scheme = str(record.get("Scheme", ""))
    broad = str(record.get("Broad Category", "Equity"))
    sub = str(record.get("Category", ""))
    risk = str(record.get("Risk", "Moderate"))
    st.markdown(
        f"""
        <div style="margin-bottom:10px">
          <div style="font-size:18px;font-weight:800;color:#0f172a;line-height:1.3">{escape(scheme)}</div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:6px">
            <span class="sa-sector-chip">{escape(broad)} · {escape(sub)}</span>
            <span class="sa-sector-chip">Direct Growth</span>
            {_risk_badge_html(risk)}
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Latest NAV", f"₹{float(record.get('NAV (₹)', 0)):,.2f}", f"As of {record.get('As of', 'N/A')}", delta_color="off", border=True)
    c2.metric("1Y return", f"{float(record['1Y %']):+.2f}%" if pd.notna(record.get("1Y %")) else "N/A", border=True)
    c3.metric("3Y CAGR", f"{float(record['3Y CAGR %']):+.2f}%" if pd.notna(record.get("3Y CAGR %")) else "N/A", border=True)
    c4.metric("Expense ratio", "Verify", "AMC / Groww", delta_color="off", border=True)

    st.info(
        f"**Why ranked ({float(record.get('Confidence %', 0)):.0f}%):** {record.get('Why choose', '')}  \n"
        f"**Suggested horizon:** {record.get('Hold period', '—')} · "
        f"**Volatility:** {record.get('Vol %', '—')}% · **1Y Max DD:** {record.get('Max DD %', '—')}%"
    )
    try:
        nav_data, _ = mutual_fund_nav(code)
    except Exception:
        nav_data = pd.DataFrame()
    if not nav_data.empty:
        st.line_chart(nav_data.set_index("date")["nav"], height=280, width="stretch", alt=f"Historical NAV chart for {scheme}")
    else:
        st.caption("NAV history unavailable right now.")
    st.caption(
        "Source: MFAPI (AMFI daily EOD NAV). Expense ratio is not supplied by MFAPI and is never estimated. "
        "Past performance does not guarantee future returns."
    )


def _render_top_stock_cards(top_df: pd.DataFrame, stockagent_db, key_prefix: str = "top10") -> None:
    records = top_df.to_dict(orient="records")
    for start in range(0, len(records), 2):
        cols = st.columns(2)
        for col, rec in zip(cols, records[start:start + 2]):
            sym = str(rec.get("symbol", "")).upper()
            company = str(rec.get("company_name") or COMPANY_DISPLAY_NAMES.get(sym, sym))
            sector = str(rec.get("sector", "Diversified"))
            signal = str(rec.get("signal", "Watch"))
            tag_class = (
                "tag-buy" if signal in {"Strong setup", "Consider"}
                else "tag-sell" if signal == "Avoid"
                else "tag-hold"
            )
            ai_badge = " · AI" if rec.get("ai_enriched") else ""
            price = float(rec.get("price") or 0.0)
            mcap = str(rec.get("market_cap_display") or "N/A")
            with col:
                st.markdown(
                    f"""
                    <div class="sa-stock-card">
                      <div class="sa-card-head">
                        <div class="sa-brand-row">
                          {_monogram_svg(sym)}
                          <div style="min-width:0">
                            <div class="sa-company" title="{escape(company)}">#{int(rec['rank'])} {escape(company)}</div>
                            <div class="sa-sym-line">
                              <span style="font-weight:700;color:#334155">{escape(sym)}</span>
                              <span class="sa-sector-chip">{escape(sector)}</span>
                            </div>
                          </div>
                        </div>
                        <span class="{tag_class}">{escape(signal)}{ai_badge} · {float(rec['confidence_pct']):.0f}%</span>
                      </div>
                      <div class="sa-price-row">
                        <div class="sa-price">₹{price:,.2f}</div>
                        {_pct_pill_html(rec.get('today_pct'))}
                      </div>
                      <div class="sa-kpi-grid">
                        <div class="sa-kpi-item"><span>Market cap</span><b>{escape(mcap)}</b></div>
                        <div class="sa-kpi-item"><span>Target (est.)</span><b style="color:#15803d">₹{float(rec['target_price']):,.0f}</b></div>
                        <div class="sa-kpi-item"><span>Stop loss</span><b style="color:#b91c1c">₹{float(rec['stop_loss']):,.0f}</b></div>
                        <div class="sa-kpi-item"><span>Upside / RSI</span><b style="color:#0284c7">+{float(rec['expected_upside_pct']):.1f}% · {float(rec.get('rsi', 0)):.0f}</b></div>
                      </div>
                      <div class="sa-why"><b>Hold:</b> {escape(str(rec.get('hold_days', '')))} · <b>Why:</b> {escape(str(rec.get('why_choose', '')))}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if st.button("View Details →", key=f"{key_prefix}_details_{sym}", width="stretch"):
                    _open_stock_details_dialog(rec, stockagent_db)


def _render_sector_detail_view(sector_name: str, quotes: dict, stockagent_db) -> None:
    meta = SECTOR_BASKETS[sector_name]
    emoji = _SECTOR_EMOJIS.get(sector_name, "📊")
    accent = meta["accent"]
    bg = meta["bg"]
    sector_symbols = tuple(sym for sym, _, _ in meta["stocks"])
    sector_names = list(SECTOR_BASKETS.keys())

    nav_c1, nav_c2 = st.columns([1.2, 2.2], vertical_alignment="center")
    with nav_c1:
        if st.button("← All 12 Sectors", key="sec_back_all", type="secondary", width="stretch"):
            st.session_state.pop("selected_sector", None)
            st.rerun()
    with nav_c2:
        picked_sector = st.selectbox(
            "Jump to sector",
            sector_names,
            index=sector_names.index(sector_name),
            label_visibility="collapsed",
            key="sec_quick_jump",
        )
        if picked_sector != sector_name:
            st.session_state["selected_sector"] = picked_sector
            st.rerun()

    changes = [
        float(quotes[sym]["change_pct"])
        for sym in sector_symbols
        if sym in quotes and quotes[sym].get("change_pct") is not None
    ]
    avg_pill = _pct_pill_html(sum(changes) / len(changes), prefix="Avg ") if changes else ""
    st.markdown(
        f"""
        <div class="sa-sector-hero" style="border-left:5px solid {accent}">
          <div class="sa-sector-top">
            <div class="sa-sector-title" style="font-size:21px">
              <span class="sa-sector-icon" style="width:42px;height:42px;background:{bg};color:{accent};font-size:21px">{emoji}</span>
              <span>{escape(sector_name)}</span>
            </div>
            {avg_pill}
          </div>
          <div class="sa-sector-meta" style="margin-top:6px;font-size:13px">
            Top 10 curated NSE stocks · Click <b>Analyze Top 10</b> below for 12-factor ranking, market caps, targets, stop-loss, and candlestick charts.
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    act_c1, act_c2 = st.columns([2.1, 1.3], vertical_alignment="center")
    with act_c1:
        run_sector_scan = st.button(
            f"✨ Analyze Top 10 in {sector_name} (12 factors)",
            key=f"sec_analyze_{sector_name}",
            type="primary",
            width="stretch",
        )
    with act_c2:
        refresh_sector_quotes = st.button(
            "🔄 Refresh prices",
            key=f"sec_quotes_{sector_name}",
            type="secondary",
            width="stretch",
        )

    if refresh_sector_quotes:
        with st.spinner(f"Fetching latest prices for {sector_name}..."):
            try:
                fresh = quick_quote_table(sector_symbols)
                merged = dict(st.session_state.get("sector_basket_quotes") or {})
                merged.update(fresh)
                st.session_state["sector_basket_quotes"] = merged
                st.session_state["sector_basket_updated_at"] = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
                quotes = merged
            except Exception as exc:
                st.warning(f"Could not refresh prices for {sector_name}: {exc}")

    analysis_cache = st.session_state.setdefault("sector_analysis_cache", {})
    analysis_ts = st.session_state.setdefault("sector_analysis_timestamps", {})

    if run_sector_scan:
        with st.spinner(f"Analyzing 10 {sector_name} stocks across 12 technical factors..."):
            try:
                raw = analyse(sector_symbols)
                if raw.empty:
                    analysis_cache[sector_name] = pd.DataFrame()
                else:
                    caps = stock_market_caps(tuple(raw["symbol"].tolist()))
                    enriched = enrich_stock_recommendations(raw, market_caps=caps)
                    enriched["ai_enriched"] = False
                    analysis_cache[sector_name] = enriched
                analysis_ts[sector_name] = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
            except Exception as exc:
                st.error(f"Could not analyze {sector_name}: {exc}", icon=":material/error:")

    analyzed_df = analysis_cache.get(sector_name)
    if analyzed_df is not None:
        if analyzed_df.empty:
            st.warning(f"No usable history returned for {sector_name} right now. Try again shortly.")
        else:
            latest_date = str(analyzed_df["date"].iloc[0]) if "date" in analyzed_df.columns else "N/A"
            st.caption(
                f"Ranked {len(analyzed_df)} stocks in {sector_name} · "
                f"Analyzed {analysis_ts.get(sector_name, '')} · Data date: {latest_date} · Yahoo Finance (delayed)"
            )
            safe_prefix = "sec_" + "".join(ch for ch in sector_name.lower() if ch.isalnum())
            _render_top_stock_cards(analyzed_df, stockagent_db, key_prefix=safe_prefix)
            with st.expander("View comparison table", expanded=False):
                display_cols = [
                    "rank", "symbol", "company_name", "price", "today_pct",
                    "market_cap_display", "target_price", "stop_loss",
                    "expected_upside_pct", "hold_days", "confidence_pct", "signal",
                ]
                table_df = analyzed_df[display_cols].rename(columns={
                    "rank": "Rank", "symbol": "Symbol", "company_name": "Company",
                    "price": "Current ₹", "today_pct": "1D %", "market_cap_display": "Market Cap",
                    "target_price": "Target ₹", "stop_loss": "Stop ₹",
                    "expected_upside_pct": "Upside %", "hold_days": "Hold",
                    "confidence_pct": "Conf %", "signal": "Signal",
                })
                st.dataframe(table_df, hide_index=True, width="stretch", alt=f"Ranked Top 10 stocks in {sector_name}")
    else:
        st.info(
            f"Click **Analyze Top 10 in {sector_name}** above to score all 10 stocks with targets, "
            "stop-loss, market caps, RSI, confidence %, and interactive candlestick charts."
        )

    st.markdown(f"#### All 10 stocks in {sector_name}")
    rows_html = []
    for idx, (sym, company_name, reason) in enumerate(meta["stocks"], start=1):
        q = quotes.get(sym) or {}
        price_txt = f"₹{float(q['price']):,.2f}" if q.get("price") is not None else "—"
        as_of = f" · {q['as_of']}" if q.get("as_of") else ""
        rows_html.append(
            f"""
            <div class="sa-sector-stock-row">
              <div class="sa-sector-stock-left">
                <div class="sa-sector-stock-name">#{idx} {escape(company_name)} <span style="color:#64748b;font-weight:600">· {escape(sym)}</span></div>
                <div class="sa-sector-stock-reason">{escape(reason)}{escape(as_of)}</div>
              </div>
              <div class="sa-sector-stock-right">
                <div class="sa-sector-stock-price">{escape(price_txt)}</div>
                {_pct_pill_html(q.get('change_pct'))}
              </div>
            </div>
            """
        )
    st.markdown("".join(rows_html), unsafe_allow_html=True)

    wl_c1, wl_c2 = st.columns([2.2, 1.2], vertical_alignment="bottom")
    with wl_c1:
        pick = st.selectbox("Add a sector stock to Watchlist", list(sector_symbols), key=f"sec_detail_pick_{sector_name}")
    with wl_c2:
        if st.button(f"🔖 Watch {pick}", key=f"sec_detail_watch_{sector_name}", type="secondary", width="stretch"):
            _save_to_watchlist(
                stockagent_db,
                pick,
                COMPANY_DISPLAY_NAMES.get(pick, pick),
                "STOCK",
                notes=f"Sector Top 10: {sector_name}",
                target_price=(quotes.get(pick) or {}).get("price"),
            )


def _render_sector_baskets(stockagent_db) -> None:
    st.markdown(
        '<div class="sa-section-title">Sector-wise Stocks (12 Sectors × Top 10)</div>'
        '<div class="sa-section-sub">Click any sector card button to open all 10 stocks and run full 12-factor analysis — or preview the Top 5 right in the grid.</div>',
        unsafe_allow_html=True,
    )
    quotes = st.session_state.get("sector_basket_quotes") or {}
    selected_sector = st.session_state.get("selected_sector")
    if selected_sector and selected_sector in SECTOR_BASKETS:
        _render_sector_detail_view(selected_sector, quotes, stockagent_db)
        return

    all_sector_symbols = tuple(
        sorted({sym for meta in SECTOR_BASKETS.values() for sym, _, _ in meta["stocks"]})
    )
    s_btn_col, s_info_col = st.columns([1.6, 2.4], vertical_alignment="center")
    with s_btn_col:
        if st.button("🔄 Load live sector prices", key="load_sector_quotes", type="secondary", width="stretch"):
            with st.spinner(f"Fetching latest prices for {len(all_sector_symbols)} unique sector stocks..."):
                try:
                    quotes = quick_quote_table(all_sector_symbols)
                    st.session_state["sector_basket_quotes"] = quotes
                    st.session_state["sector_basket_updated_at"] = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
                except Exception as exc:
                    st.warning(f"Could not fetch sector quotes: {exc}")
    updated_at = st.session_state.get("sector_basket_updated_at")
    with s_info_col:
        if updated_at:
            st.caption(
                f"Quotes loaded for {len(quotes)}/{len(all_sector_symbols)} stocks · "
                f"{updated_at} (Yahoo Finance, delayed)"
            )
        else:
            st.caption("Click **Load live sector prices** for delayed 1D changes across all 12 sectors, or click any sector below.")

    analysis_cache = st.session_state.get("sector_analysis_cache") or {}
    sector_items = list(SECTOR_BASKETS.items())
    for start in range(0, len(sector_items), 2):
        cols = st.columns(2)
        for col, (sector_name, meta) in zip(cols, sector_items[start:start + 2]):
            emoji = _SECTOR_EMOJIS.get(sector_name, "📊")
            accent = meta["accent"]
            bg = meta["bg"]
            all_stocks = meta["stocks"]
            top5 = all_stocks[:5]
            changes = [
                float(quotes[sym]["change_pct"])
                for sym, _, _ in all_stocks
                if sym in quotes and quotes[sym].get("change_pct") is not None
            ]
            avg_pill = _pct_pill_html(sum(changes) / len(changes), prefix="Avg ") if changes else ""
            analyzed = sector_name in analysis_cache and not analysis_cache[sector_name].empty
            status_text = "10 stocks · Analyzed ✓" if analyzed else "10 curated stocks · Top 5 preview"
            with col:
                st.markdown(
                    f"""
                    <div class="sa-sector-header" style="border-left:4px solid {accent}">
                      <div class="sa-sector-top">
                        <div class="sa-sector-title">
                          <span class="sa-sector-icon" style="background:{bg};color:{accent}">{emoji}</span>
                          <span>{escape(sector_name)}</span>
                        </div>
                        {avg_pill}
                      </div>
                      <div class="sa-sector-meta">{escape(status_text)}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if st.button(
                    f"Explore & Analyze Top 10 →",
                    key=f"sec_open_{sector_name}",
                    type="primary" if analyzed else "secondary",
                    width="stretch",
                ):
                    st.session_state["selected_sector"] = sector_name
                    st.rerun()
                with st.expander(f"Preview Top 5 in {sector_name}", expanded=False):
                    rows_html = []
                    for sym, company_name, reason in top5:
                        q = quotes.get(sym) or {}
                        price_txt = f"₹{float(q['price']):,.2f}" if q.get("price") is not None else "—"
                        rows_html.append(
                            f"""
                            <div class="sa-sector-stock-row">
                              <div class="sa-sector-stock-left">
                                <div class="sa-sector-stock-name">{escape(company_name)} <span style="color:#64748b;font-weight:600">· {escape(sym)}</span></div>
                                <div class="sa-sector-stock-reason">{escape(reason)}</div>
                              </div>
                              <div class="sa-sector-stock-right">
                                <div class="sa-sector-stock-price">{escape(price_txt)}</div>
                                {_pct_pill_html(q.get('change_pct'))}
                              </div>
                            </div>
                            """
                        )
                    st.markdown("".join(rows_html), unsafe_allow_html=True)
                    if st.button("Quick overview modal", key=f"sec_view_{sector_name}", width="stretch"):
                        _open_sector_dialog(sector_name, quotes, stockagent_db)


def _render_stocks_tab(stockagent_db) -> None:
    now_ist = datetime.now(IST).strftime("%d %b %Y · %I:%M %p IST")
    st.markdown(
        f"""
        <div class="sa-section-title">Stocks dashboard</div>
        <div class="sa-section-sub">Delayed NSE market data · Updated view {escape(now_ist)} · Multi-factor metrics are informational, not guaranteed returns.</div>
        <div class="sa-overview-grid">
          <div class="sa-overview-tile">
            <div class="sa-overview-kicker">Market overview</div>
            <div class="sa-overview-heading">NSE Large &amp; Mid Caps</div>
            <div class="sa-overview-meta">60 curated liquid leaders</div>
          </div>
          <div class="sa-overview-tile">
            <div class="sa-overview-kicker">Stock discovery</div>
            <div class="sa-overview-heading">Top 10 Stocks</div>
            <div class="sa-overview-meta">Ranked cards + candlestick dialog</div>
          </div>
          <div class="sa-overview-tile">
            <div class="sa-overview-kicker">Sector explorer</div>
            <div class="sa-overview-heading">12 Sectors × Top 10</div>
            <div class="sa-overview-meta">Click any sector to analyze</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 1. Top 10 Stocks
    st.markdown(
        '<div class="sa-section-title">🏆 Top 10 Stocks</div>'
        '<div class="sa-section-sub">Scans 60 liquid NSE stocks across 12 technical factors (MA20/50/200, golden cross, RSI, MACD, 1M–1Y returns, Bollinger squeeze, volatility, and volume).</div>',
        unsafe_allow_html=True,
    )
    use_gemini = bool(os.getenv("GEMINI_API_KEY", "").strip())
    if st.button(
        "✨ Scan Top 10 Stocks" + (" (with Gemini AI notes)" if use_gemini else " (multi-factor)"),
        key="scan_top10_stocks",
        type="primary",
        width="stretch",
    ):
        with st.spinner("Scanning technical factors and fetching market caps for Top 10 stocks..."):
            try:
                raw = analyse(CURATED_TOP_STOCK_UNIVERSE)
                ranked = enrich_stock_recommendations(raw).head(10).copy()
                if not ranked.empty:
                    caps = stock_market_caps(tuple(ranked["symbol"].tolist()))
                    ranked = enrich_stock_recommendations(
                        raw[raw["symbol"].isin(ranked["symbol"].tolist())],
                        market_caps=caps,
                    ).head(10).copy()
                    ranked["ai_enriched"] = False
                    if use_gemini:
                        try:
                            from portfolio_refresh import enrich_top_picks_with_gemini

                            ai_notes = enrich_top_picks_with_gemini(
                                ranked.to_dict(orient="records")
                            )
                            for idx, row in ranked.iterrows():
                                sym = str(row["symbol"]).upper()
                                if sym in ai_notes:
                                    ranked.at[idx, "why_choose"] = ai_notes[sym]["why_choose"]
                                    ranked.at[idx, "ai_enriched"] = True
                        except Exception:
                            logging.warning("Gemini Top 10 enrichment skipped.")
                st.session_state["top10_stocks_df"] = ranked
                st.session_state["top10_stocks_updated_at"] = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
            except Exception as exc:
                st.error(f"Could not scan Top 10 stocks: {exc}", icon=":material/error:")

    top_stocks_df = st.session_state.get("top10_stocks_df")
    if top_stocks_df is not None:
        if top_stocks_df.empty:
            st.warning("No usable stock history was returned. Try again in a moment.")
        else:
            ts = st.session_state.get("top10_stocks_updated_at", "")
            latest_date = str(top_stocks_df["date"].iloc[0]) if "date" in top_stocks_df.columns else "N/A"
            st.caption(f"Last scanned: {ts} · Market data date: {latest_date} · Source: Yahoo Finance (delayed)")
            _render_top_stock_cards(top_stocks_df, stockagent_db)
            with st.expander("View Top 10 comparison table", expanded=False):
                display_cols = [
                    "rank", "symbol", "company_name", "sector", "price", "market_cap_display",
                    "target_price", "stop_loss", "expected_upside_pct", "hold_days", "confidence_pct", "signal",
                ]
                table_df = top_stocks_df[display_cols].rename(columns={
                    "rank": "Rank", "symbol": "Symbol", "company_name": "Company",
                    "sector": "Sector", "price": "Current ₹", "market_cap_display": "Market Cap",
                    "target_price": "Target ₹", "stop_loss": "Stop ₹",
                    "expected_upside_pct": "Upside %", "hold_days": "Hold",
                    "confidence_pct": "Conf %", "signal": "Signal",
                })
                st.dataframe(table_df, hide_index=True, width="stretch", alt="Top 10 multi-factor ranked NSE stocks")
    else:
        st.info("Click **Scan Top 10 Stocks** to generate ranked stock cards with real prices, market caps, KPIs, and detail modals.")

    # 2. Sector-wise Top 5 (12 Sectors)
    _render_sector_baskets(stockagent_db)

    # 3. Stock & ETF Screener (auto-opens when user searched via global top bar)
    screener_open = bool(st.session_state.get("screener_search") or st.session_state.get("screener_scan_result") is not None)
    with st.expander("🔎 Custom NSE Stock & ETF Screener", expanded=screener_open):
        st.write("Analyze a bounded stock or ETF universe using technical indicators.")
        asset_label = st.selectbox("Research universe", ["Stocks", "ETFs"], key="screener_asset_type")
        asset_type = "ETF" if asset_label == "ETFs" else "STOCK"
        universe_error = None
        try:
            universe = etf_universe() if asset_type == "ETF" else nse_universe()
        except Exception as exc:
            logging.warning("Could not load %s universe (%s).", asset_label, type(exc).__name__)
            universe = []
            universe_error = "The NSE symbol list could not be loaded right now. Try again shortly."
        if universe_error:
            st.warning(universe_error)
        search = st.text_input("Search symbol", placeholder="Example: RELIANCE", key="screener_search")
        sc1, sc2 = st.columns(2)
        scan_size = sc1.selectbox("Scan size", [50, 100, 200], index=0, key="screener_scan_size")
        limit = sc2.slider("Results limit", 5, 100, 20, key="screener_result_limit", help="Max number of results to display")
        st.caption(f"Click scan to analyze up to {scan_size} matching {asset_label.lower()}, not the full universe.")
        scan_assets = st.button(
            f"Scan {asset_label.lower()}",
            key="screener_scan_button",
            type="primary",
            width="stretch",
            disabled=not universe,
        )

        if scan_assets:
            st.session_state.pop("screener_scan_result", None)
            with st.spinner(f"Scanning {asset_label.lower()}..."):
                try:
                    symbols = _filter_universe(universe, search, scan_size)
                    st.session_state["screener_scan_result"] = analyse(tuple(symbols))
                    st.session_state["screener_scan_details"] = {
                        "query": search,
                        "scanned": len(symbols),
                        "asset_type": asset_type,
                        "asset_label": asset_label,
                    }
                except Exception as exc:
                    st.error(f"Error analyzing {asset_label.lower()}: {exc}", icon=":material/error:")

        result = st.session_state.get("screener_scan_result")
        if result is not None:
            details = st.session_state.get("screener_scan_details", {})
            result_asset_type = details.get("asset_type", asset_type)
            result_asset_label = details.get("asset_label", asset_label)
            if result.empty:
                st.warning(f"No {result_asset_label.lower()} returned usable price history.")
            else:
                enriched_scan = enrich_stock_recommendations(result)
                ranked = enriched_scan.sort_values(["confidence_pct", "score", "month_pct"], ascending=False)
                if limit < len(ranked):
                    ranked = ranked.head(limit)
                st.caption(
                    f"Last scan: {details.get('scanned', len(result))} {result_asset_label.lower()} analyzed"
                    f" • showing top {len(ranked)}; click scan again to apply changed inputs"
                )
                st.dataframe(
                    ranked[[
                        "symbol", "price", "today_pct", "month_pct", "rsi",
                        "volatility_pct", "score", "confidence_pct", "target_price",
                        "stop_loss", "expected_upside_pct", "hold_days", "signal", "why_choose",
                    ]].round(2),
                    hide_index=True,
                    width="stretch",
                    alt=f"Ranked NSE {result_asset_label.lower()} with technical scores, upside, holding days, and risk levels",
                )

                watch_symbol = st.selectbox(
                    f"Add ranked {result_asset_label.lower()} to watchlist",
                    ranked["symbol"].tolist(),
                    key="watchlist_symbol_screener",
                )
                if st.button(f"Watch selected {result_asset_label.lower()}", key="watch_selected_screener_asset", type="secondary"):
                    _save_to_watchlist(stockagent_db, watch_symbol, watch_symbol, result_asset_type)

                chart_symbol = st.selectbox("Open six-month candlestick chart", ranked["symbol"].tolist(), key="market_chart_symbol")
                try:
                    history = stock_candles(chart_symbol, "6mo")
                    frame = _format_candlestick_frame(history)
                except Exception as exc:
                    logging.warning("Could not load chart for %s (%s).", chart_symbol, type(exc).__name__)
                    frame = pd.DataFrame()
                if not frame.empty:
                    st.echarts_chart({
                        "tooltip": {"trigger": "axis"},
                        "dataZoom": [{"type": "inside"}, {"type": "slider"}],
                        "xAxis": {"type": "category", "data": frame["DateLabel"].tolist()},
                        "yAxis": {"scale": True},
                        "series": [{
                            "type": "candlestick",
                            "name": chart_symbol,
                            "data": frame[["Open", "Close", "Low", "High"]].round(2).values.tolist(),
                        }],
                    }, alt=f"Six-month candlestick chart for {chart_symbol}", height=340)
                else:
                    st.info(f"Six-month candlestick history is unavailable for {chart_symbol}.")

    # 4. Stock Market Trends (Live NSE Sector Indices)
    with st.expander("📈 Stock Market Trends — NSE Sector Indices", expanded=False):
        st.write("Live NSE sector index returns and moving-average trend direction (Yahoo Finance, delayed).")
        if st.button("Load live sector trends", key="load_sector_trends", type="secondary"):
            with st.spinner("Fetching NSE sector indices..."):
                try:
                    st.session_state["sector_trends_df"] = sector_index_performance()
                except Exception as exc:
                    st.error(f"Could not load sector trends: {exc}", icon=":material/error:")
        sector_df = st.session_state.get("sector_trends_df")
        if sector_df is not None:
            if sector_df.empty:
                st.warning("Sector index quotes are currently unavailable.")
            else:
                chart_df = sector_df.dropna(subset=["1M %"]).set_index("Sector")[["1M %"]]
                if not chart_df.empty:
                    st.bar_chart(chart_df, height=260, width="stretch", alt="1-month NSE sector returns")
                st.dataframe(sector_df, hide_index=True, width="stretch", alt="NSE sector index returns and trends")
        else:
            st.info("Click **Load live sector trends** to inspect current sector strength.")


def _render_mutual_funds_tab() -> None:
    now_ist = datetime.now(IST).strftime("%d %b %Y · %I:%M %p IST")
    st.markdown(
        f"""
        <div class="sa-section-title">Mutual Funds dashboard</div>
        <div class="sa-section-sub">Real AMFI end-of-day NAV histories via MFAPI · Viewed {escape(now_ist)} · Historical returns are not guaranteed.</div>
        <div class="sa-overview-grid">
          <div class="sa-overview-tile">
            <div class="sa-overview-kicker">Curated universe</div>
            <div class="sa-overview-heading">{len(CURATED_MUTUAL_FUND_TARGETS)} Direct Growth</div>
            <div class="sa-overview-meta">Equity (18) · Debt (4) · Hybrid (4)</div>
          </div>
          <div class="sa-overview-tile">
            <div class="sa-overview-kicker">Data accuracy</div>
            <div class="sa-overview-heading">AMFI EOD NAV</div>
            <div class="sa-overview-meta">Live MFAPI feed · zero fabricated returns</div>
          </div>
          <div class="sa-overview-tile">
            <div class="sa-overview-kicker">Costs &amp; risk</div>
            <div class="sa-overview-heading">Risk-adjusted score</div>
            <div class="sa-overview-meta">TER shown as “Check AMC / Groww”</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    mf_category = st.segmented_control(
        "Fund category",
        ["All", "Equity", "Debt", "Hybrid"],
        default="All",
        key="mf_broad_category_filter",
    ) or "All"

    if st.button("✨ Scan Top Mutual Funds", key="scan_top10_funds", type="primary", width="stretch"):
        with st.spinner("Fetching real MFAPI NAV histories across Equity, Debt & Hybrid funds..."):
            try:
                schemes = mutual_fund_list()
                scored_funds = rank_top_mutual_funds(schemes, mutual_fund_nav, limit=None)
                st.session_state["top_funds_all_df"] = scored_funds
                st.session_state["top_funds_updated_at"] = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
            except Exception as exc:
                st.error(f"Could not scan mutual funds: {exc}", icon=":material/error:")

    funds_df = st.session_state.get("top_funds_all_df")
    if funds_df is not None:
        if funds_df.empty:
            st.warning("Mutual-fund NAV histories were unavailable. Try again shortly.")
        else:
            filtered = funds_df if mf_category == "All" else funds_df[funds_df["Broad Category"] == mf_category]
            filtered = filtered.head(10).reset_index(drop=True)
            ts = st.session_state.get("top_funds_updated_at", "")
            st.caption(
                f"Showing {len(filtered)} {mf_category.lower()} Direct Growth fund(s) · "
                f"Scanned {ts} · Source: MFAPI (end-of-day NAV)"
            )
            records = filtered.to_dict(orient="records")
            for start in range(0, len(records), 2):
                cols = st.columns(2)
                for col, rec in zip(cols, records[start:start + 2]):
                    ret_1y = rec.get("1Y %")
                    cagr_3y = rec.get("3Y CAGR %")
                    ret_6m = rec.get("6M %")
                    ret_1y_txt = f"{float(ret_1y):+.1f}%" if pd.notna(ret_1y) else "N/A"
                    cagr_txt = f"{float(cagr_3y):+.1f}%" if pd.notna(cagr_3y) else "N/A"
                    ret_6m_txt = f"{float(ret_6m):+.1f}%" if pd.notna(ret_6m) else "N/A"
                    with col:
                        st.markdown(
                            f"""
                            <div class="sa-mf-card">
                              <div class="sa-card-head">
                                <div style="min-width:0">
                                  <div style="font-size:14.5px;font-weight:800;color:#0f172a;line-height:1.3">#{int(rec['Rank'])} {escape(str(rec['Scheme']))}</div>
                                  <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px">
                                    <span class="sa-sector-chip">{escape(str(rec.get('Broad Category', 'Equity')))}</span>
                                    <span class="sa-sector-chip">{escape(str(rec['Category']))}</span>
                                    {_risk_badge_html(str(rec.get('Risk', 'Moderate')))}
                                  </div>
                                </div>
                                <span class="tag-buy">{float(rec['Confidence %']):.0f}%</span>
                              </div>
                              <div class="sa-price-row">
                                <div class="sa-price">₹{float(rec['NAV (₹)']):,.2f} <span style="font-size:11px;font-weight:600;color:#64748b">NAV · {escape(str(rec['As of']))}</span></div>
                                {_pct_pill_html(ret_1y, prefix="1Y ")}
                              </div>
                              <div class="sa-kpi-grid">
                                <div class="sa-kpi-item"><span>6M return</span><b>{escape(ret_6m_txt)}</b></div>
                                <div class="sa-kpi-item"><span>1Y return</span><b>{escape(ret_1y_txt)}</b></div>
                                <div class="sa-kpi-item"><span>3Y CAGR</span><b>{escape(cagr_txt)}</b></div>
                                <div class="sa-kpi-item"><span>Vol / Max DD</span><b>{float(rec['Vol %']):.1f}% / {float(rec['Max DD %']):.1f}%</b></div>
                              </div>
                              <div class="sa-why"><b>Hold:</b> {escape(str(rec['Hold period']))} · <b>Expense ratio:</b> Check AMC / Groww · <b>Why:</b> {escape(str(rec['Why choose']))}</div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                        if st.button("View NAV Chart →", key=f"mf_details_{rec['Code']}", width="stretch"):
                            _open_fund_details_dialog(rec)

            with st.expander("View comparison table", expanded=False):
                st.dataframe(
                    filtered[[
                        "Rank", "Scheme", "Broad Category", "Category", "Risk",
                        "NAV (₹)", "6M %", "1Y %", "3Y CAGR %", "Vol %", "Max DD %",
                        "Expense Ratio", "Hold period", "Confidence %",
                    ]],
                    hide_index=True,
                    width="stretch",
                    alt="Ranked Direct Growth mutual funds by category",
                )
    else:
        st.info("Click **Scan Top Mutual Funds** to compare Equity, Debt, and Hybrid Direct Growth schemes using real MFAPI NAV histories.")

    with st.expander("🔎 Search all MFAPI mutual fund schemes", expanded=True):
        st.write("Search Indian mutual-fund schemes from MFAPI and inspect historical NAV trends.")
        try:
            fund_data = mutual_fund_list()
            if fund_data.empty:
                st.warning("No mutual fund data available.")
            else:
                fund_query = st.text_input(
                    "Search mutual fund scheme",
                    placeholder="Example: Parag Parikh, Nifty 50 Index, HDFC Corporate Bond",
                    key="mf_search_query",
                ).strip()
                filtered_funds = fund_data
                if fund_query:
                    mask = fund_data["name"].str.contains(
                        fund_query, case=False, regex=False, na=False
                    ) | fund_data["code"].str.contains(
                        fund_query, case=False, regex=False, na=False
                    )
                    filtered_funds = fund_data[mask]
                display_funds = filtered_funds.head(50)
                if display_funds.empty:
                    st.info(f"No mutual-fund schemes matched \"{fund_query}\".")
                else:
                    st.caption(
                        f"Showing {len(display_funds)} of {len(filtered_funds):,} matching scheme(s) "
                        "from MFAPI. Select a scheme to calculate NAV history and returns."
                    )
                    st.dataframe(
                        display_funds.rename(
                            columns={"code": "Scheme code", "name": "Scheme name"}
                        )[["Scheme code", "Scheme name"]],
                        hide_index=True,
                        width="stretch",
                        alt="Matching mutual fund schemes from MFAPI",
                    )

                    code_to_name = dict(zip(display_funds["code"], display_funds["name"]))
                    fund_choice = st.selectbox(
                        "Select a mutual fund",
                        display_funds["code"].tolist(),
                        format_func=lambda code: f"{code_to_name.get(code, code)} ({code})",
                        key="mf_selected_code",
                    )
                    if st.button("Show NAV history", type="primary", key="mf_show_nav"):
                        with st.spinner("Fetching NAV history..."):
                            try:
                                nav_data, fund_name = mutual_fund_nav(fund_choice)
                                if nav_data.empty:
                                    st.warning("No NAV data found for this fund.")
                                else:
                                    latest_nav = float(nav_data["nav"].iloc[-1])
                                    latest_date = nav_data["date"].iloc[-1]
                                    metric_cols = st.columns(5)
                                    metric_cols[0].metric(
                                        "Latest NAV",
                                        f"₹{latest_nav:,.4f}",
                                        f"As of {latest_date:%d %b %Y}",
                                        delta_color="off",
                                        border=True,
                                    )
                                    for col, (label, months) in zip(
                                        metric_cols[1:],
                                        (("1M return", 1), ("3M return", 3), ("6M return", 6), ("1Y return", 12)),
                                    ):
                                        ret = _nav_period_return(nav_data, months)
                                        col.metric(
                                            label,
                                            f"{ret:+.2f}%" if ret is not None else "N/A",
                                            border=True,
                                        )
                                    st.line_chart(
                                        nav_data.set_index("date")["nav"],
                                        height=300,
                                        width="stretch",
                                        alt=f"Historical NAV chart for {fund_name or fund_choice}",
                                    )
                                    st.caption(
                                        f"Source: MFAPI · {fund_name or code_to_name.get(fund_choice, fund_choice)}. "
                                        "Expense ratio is not provided by MFAPI. Historical returns are informational only."
                                    )
                            except Exception as exc:
                                st.error(f"Error fetching NAV data: {exc}", icon=":material/error:")
        except Exception as exc:
            st.error(f"Error loading mutual fund data: {exc}", icon=":material/error:")


def render_market_intelligence(stockagent_db) -> None:
    active_tab = st.session_state.get("mi_active_tab", "Stocks")
    if active_tab not in ("Stocks", "Mutual Funds"):
        active_tab = "Stocks"
        st.session_state["mi_active_tab"] = active_tab

    # Two independent prominent tab cards matching the reference fintech layout
    with st.container(key="mi_tab_cards"):
        tab_col1, tab_col2 = st.columns(2)
        with tab_col1:
            if st.button(
                ":material/trending_up:  Stocks",
                key="mi_tab_stocks",
                type="primary" if active_tab == "Stocks" else "secondary",
                width="stretch",
            ):
                if active_tab != "Stocks":
                    st.session_state["mi_active_tab"] = "Stocks"
                    st.rerun()
        with tab_col2:
            if st.button(
                ":material/account_balance_wallet:  Mutual Funds",
                key="mi_tab_funds",
                type="primary" if active_tab == "Mutual Funds" else "secondary",
                width="stretch",
            ):
                if active_tab != "Mutual Funds":
                    st.session_state["mi_active_tab"] = "Mutual Funds"
                    st.rerun()

    if active_tab == "Stocks":
        _render_stocks_tab(stockagent_db)
    else:
        _render_mutual_funds_tab()
