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


@st.cache_data(ttl=3600, max_entries=50)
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
    r = requests.get(f"https://api.mfapi.in/mf/{code}", timeout=30)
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
    return yf.download(f"{symbol}.NS", period=period, interval="1d", auto_adjust=True, progress=False)


@st.cache_data(ttl=300, max_entries=2)
def market_index_quotes():
    return market_data.market_index_quotes()
