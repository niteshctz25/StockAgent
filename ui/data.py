import pandas as pd
import requests
import streamlit as st
import yfinance as yf

import market_data
from market_data import close_series


@st.cache_data(ttl=86400, max_entries=2)
def nse_security_master():
    return market_data.nse_security_master()


@st.cache_data(ttl=86400, max_entries=2)
def nse_universe():
    master = nse_security_master()
    if {"series", "isin", "name", "symbol"}.issubset(master.columns):
        return market_data.nse_stock_universe(master)
    return sorted(set(master["symbol"].dropna().astype(str).str.strip().str.upper()))


@st.cache_data(ttl=86400, max_entries=20)
def etf_universe():
    fallbacks = [
        "NIFTYBEES", "BANKBEES", "JUNIORBEES", "GOLDBEES", "SILVERBEES",
        "ITBEES", "CPSEETF", "MOM50", "MID150BEES", "MON100"
    ]
    return sorted(set(fallbacks))


@st.cache_data(ttl=120, max_entries=50)
def live_prices(symbols):
    symbols = tuple(sorted({str(s).strip().upper() for s in symbols if str(s).strip()}))
    if not symbols:
        return pd.Series(dtype="float64")
    data = yf.download([f"{s}.NS" for s in symbols], period="5d", interval="5m",
                       group_by="ticker", auto_adjust=True, progress=False, threads=True)
    live = {}
    for symbol in symbols:
        try:
            close = close_series(data, symbol, len(symbols))
            if not close.empty:
                price = float(close.iloc[-1])
                if pd.notna(price) and price > 0:
                    live[symbol] = price
        except (KeyError, TypeError, ValueError, AttributeError):
            pass
    return pd.Series(live, dtype="float64")


@st.cache_data(ttl=300, max_entries=100, show_spinner="Analyzing technical factors")
def analyse(symbols):
    return market_data.analyse_symbols(symbols)


@st.cache_data(ttl=86400, max_entries=100)
def mutual_fund_list():
    r = requests.get("https://api.mfapi.in/mf", timeout=30)
    r.raise_for_status()
    records = r.json()
    if not isinstance(records, list):
        return pd.DataFrame(columns=["code", "name"])
    df = pd.DataFrame(records).rename(columns={"schemeCode": "code", "schemeName": "name"})
    if not {"code", "name"}.issubset(df.columns):
        return pd.DataFrame(columns=["code", "name"])
    df = df.dropna(subset=["code", "name"]).copy()
    df["code"] = df["code"].astype(str).str.strip()
    df["name"] = df["name"].astype(str).str.strip()
    return df.reset_index(drop=True)


@st.cache_data(ttl=3600, max_entries=100)
def mutual_fund_nav(code):
    import re

    clean_code = str(code or "").strip()
    if not re.fullmatch(r"\d{1,10}", clean_code):
        raise ValueError("Invalid mutual fund scheme code.")
    r = requests.get(f"https://api.mfapi.in/mf/{clean_code}", timeout=30)
    r.raise_for_status()
    payload = r.json()
    if payload.get("status") != "SUCCESS" or not isinstance(payload.get("data"), list):
        return pd.DataFrame(), ""
    df = pd.DataFrame(payload["data"])
    if not {"date", "nav"}.issubset(df.columns):
        return pd.DataFrame(), payload.get("meta", {}).get("scheme_name", "")
    df["nav"] = pd.to_numeric(df["nav"], errors="coerce")
    df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y", errors="coerce")
    df = df.dropna(subset=["date", "nav"]).sort_values("date")
    return df, payload.get("meta", {}).get("scheme_name", "")


@st.cache_data(ttl=300, max_entries=100)
def stock_candles(symbol, period="6mo"):
    import re

    clean_symbol = str(symbol or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9._-]{1,40}", clean_symbol):
        raise ValueError("Invalid market symbol.")
    safe_period = period if period in {"1mo", "3mo", "6mo", "1y", "2y"} else "6mo"
    return yf.download(f"{clean_symbol}.NS", period=safe_period, interval="1d", auto_adjust=True, progress=False)


@st.cache_data(ttl=300, max_entries=2)
def market_index_quotes():
    return market_data.market_index_quotes()


@st.cache_data(ttl=900, max_entries=2)
def sector_index_performance():
    return market_data.sector_index_performance()


@st.cache_data(ttl=21600, max_entries=5)
def stock_market_caps(symbols):
    normalized = tuple(sorted({str(s).strip().upper() for s in symbols if str(s).strip()}))
    return market_data.stock_market_caps(normalized)


@st.cache_data(ttl=300, max_entries=20)
def quick_quote_table(symbols):
    normalized = tuple(sorted({str(s).strip().upper() for s in symbols if str(s).strip()}))
    return market_data.quick_quote_table(normalized)


@st.cache_data(ttl=120, max_entries=100)
def live_price_for_exchange(symbol: str, exchange: str = "NSE") -> float | None:
    import re

    clean_symbol = str(symbol or "").strip().upper()
    if not clean_symbol or not re.fullmatch(r"[A-Z0-9._-]{1,40}", clean_symbol):
        return None
    suffix = ".BO" if str(exchange or "NSE").upper() == "BSE" else ".NS"
    ticker = f"{clean_symbol}{suffix}"
    for period, interval in (("5d", "5m"), ("5d", "1d")):
        try:
            frame = yf.download(
                ticker,
                period=period,
                interval=interval,
                auto_adjust=True,
                progress=False,
                threads=False,
            )
            if frame is None or frame.empty:
                continue
            close = frame["Close"] if "Close" in frame.columns else pd.Series(dtype="float64")
            if isinstance(close, pd.DataFrame):
                close = close.iloc[:, 0]
            close = pd.to_numeric(close, errors="coerce").dropna()
            if not close.empty:
                price = float(close.iloc[-1])
                if pd.notna(price) and price > 0:
                    return round(price, 2)
        except Exception:
            continue
    return None


@st.cache_data(ttl=120, max_entries=50)
def cached_prices_by_exchange(items) -> dict[tuple[str, str], float]:
    normalized = tuple(
        sorted({
            (str(sym).strip().upper(), "BSE" if str(ex or "NSE").strip().upper() == "BSE" else "NSE")
            for sym, ex in items
            if str(sym).strip()
        })
    )
    if not normalized:
        return {}
    return market_data.latest_prices_by_exchange(normalized)


def fresh_prices_by_exchange(items) -> dict[tuple[str, str], float]:
    """Uncached Yahoo Finance fetch for explicit user-triggered Virtual Portfolio refreshes."""
    normalized = tuple(
        sorted({
            (str(sym).strip().upper(), "BSE" if str(ex or "NSE").strip().upper() == "BSE" else "NSE")
            for sym, ex in items
            if str(sym).strip()
        })
    )
    if not normalized:
        return {}
    return market_data.latest_prices_by_exchange(normalized)
