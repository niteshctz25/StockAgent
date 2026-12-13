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
    return market_data.analyse_symbols(symbols)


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


@st.cache_data(ttl=300, max_entries=2)
def market_index_quotes():
    return market_data.market_index_quotes()
