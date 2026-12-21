from __future__ import annotations

import io
import re
from collections.abc import Iterable
from typing import Any

import numpy as np
import pandas as pd
import requests
import yfinance as yf


_NSE_EQUITIES_URL = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
_NSE_HEADERS = {"User-Agent": "Mozilla/5.0"}
_MARKET_INDEX_TICKERS = {
    "NIFTY 50": "^NSEI",
    "SENSEX": "^BSESN",
    "NIFTY BANK": "^NSEBANK",
}
_ANALYSIS_COLUMNS = [
    "symbol", "price", "today_pct", "month_pct", "six_month_pct",
    "return_1m_pct", "return_2m_pct", "return_3m_pct", "return_6m_pct",
    "return_1y_pct", "rsi",
    "volatility_pct", "score", "action", "target_1m", "stop_loss", "atr",
    "ma20", "ma50", "ma200", "macd", "macd_signal", "bollinger_width",
    "volume_ratio", "avg_daily_value_20d", "date",
]


def _column_series(frame: pd.DataFrame, field: str, ticker: str) -> pd.Series:
    if not isinstance(frame.columns, pd.MultiIndex):
        if field in frame.columns:
            values = frame[field]
            if isinstance(values, pd.DataFrame):
                values = values.iloc[:, 0]
            return values.dropna()
        return pd.Series(dtype="float64")

    ticker_name = f"{ticker}.NS"
    for candidate in ((ticker_name, field), (field, ticker_name)):
        if candidate in frame.columns:
            return frame[candidate].dropna()
    return pd.Series(dtype="float64")


def close_series(
    frame: pd.DataFrame | pd.Series, symbol: str, symbols_count: int | None = None
) -> pd.Series:
    if isinstance(frame, pd.Series):
        return frame.dropna()
    return _column_series(frame, "Close", symbol)


def nse_security_master() -> pd.DataFrame:
    response = requests.get(_NSE_EQUITIES_URL, headers=_NSE_HEADERS, timeout=20)
    response.raise_for_status()
    frame = pd.read_csv(io.StringIO(response.text))
    frame.columns = frame.columns.str.strip().str.upper()
    required = {"SYMBOL", "NAME OF COMPANY", "SERIES", "ISIN NUMBER"}
    if not required.issubset(frame.columns):
        raise ValueError("NSE security master is missing required columns.")
    result = frame.loc[:, ["SYMBOL", "NAME OF COMPANY", "SERIES", "ISIN NUMBER"]].copy()
    result.columns = ["symbol", "name", "series", "isin"]
    for column in result.columns:
        result[column] = result[column].fillna("").astype(str).str.strip()
    result["symbol"] = result["symbol"].str.upper()
    result["series"] = result["series"].str.upper()
    result["isin"] = result["isin"].str.upper()
    return result[result["symbol"] != ""].drop_duplicates("symbol").reset_index(drop=True)


def nse_stock_universe(master: pd.DataFrame) -> list[str]:
    equities = master[master["series"].eq("EQ")].copy()
    equities = equities[
        equities["isin"].str.startswith("INE")
        & ~equities["name"].str.contains(r"\bETF\b", case=False, regex=True, na=False)
    ]
    return sorted(set(equities["symbol"].str.upper()))


def _filter_universe(universe: Iterable[str], query: str, limit: int) -> list[str]:
    normalized_query = str(query or "").strip().upper()
    matches = (
        [symbol for symbol in universe if normalized_query in str(symbol).upper()]
        if normalized_query
        else list(universe)
    )
    return matches[:limit]


def analyse_symbols(symbols: Iterable[str], *, strict: bool = False) -> pd.DataFrame:
    normalized = tuple(sorted({str(symbol).strip().upper() for symbol in symbols if str(symbol).strip()}))
    if not normalized:
        return pd.DataFrame(columns=_ANALYSIS_COLUMNS)

    output: list[dict[str, Any]] = []
    batch_size = 25
    failed_batches = 0
    for start in range(0, len(normalized), batch_size):
        batch = normalized[start:start + batch_size]
        try:
            data = yf.download(
                [f"{symbol}.NS" for symbol in batch],
                period="1y",
                interval="1d",
                group_by="ticker",
                auto_adjust=True,
                progress=False,
                threads=True,
            )
        except Exception:
            failed_batches += 1
            continue

        for symbol in batch:
            try:
                close = close_series(data, symbol)
                if len(close) < 200:
                    continue
                volume = _column_series(data, "Volume", symbol)
                price = float(close.iloc[-1])
                ma20 = float(close.tail(20).mean())
                ma50 = float(close.tail(50).mean())
                ma200 = float(close.tail(200).mean())

                delta = close.diff()
                gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
                loss = -delta.clip(upper=0).ewm(alpha=1 / 14, adjust=False).mean()
                avg_gain = float(gain.iloc[-1])
                avg_loss = float(loss.iloc[-1])
                if avg_loss == 0:
                    rsi = 50.0 if avg_gain == 0 else 100.0
                else:
                    rs = avg_gain / avg_loss
                    rsi = 100 - (100 / (1 + rs))

                ema12 = close.ewm(span=12, adjust=False).mean()
                ema26 = close.ewm(span=26, adjust=False).mean()
                macd = ema12.iloc[-1] - ema26.iloc[-1]
                macd_signal = (ema12 - ema26).ewm(span=9, adjust=False).mean().iloc[-1]

                rolling = close.tail(20)
                upper = rolling.mean() + 2 * rolling.std()
                lower = rolling.mean() - 2 * rolling.std()
                squeeze = float((upper - lower) / max(price, 1))

                returns = close.pct_change().dropna()
                volatility = float(returns.tail(63).std() * np.sqrt(252) * 100)
                horizon_returns = {
                    "return_1m_pct": (price / close.iloc[-22] - 1) * 100,
                    "return_2m_pct": (price / close.iloc[-43] - 1) * 100,
                    "return_3m_pct": (price / close.iloc[-64] - 1) * 100,
                    "return_6m_pct": (price / close.iloc[-127] - 1) * 100,
                    "return_1y_pct": (
                        (price / close.iloc[-253] - 1) * 100
                        if len(close) >= 253 else None
                    ),
                }
                month_return = float(horizon_returns["return_1m_pct"])
                six_month_return = float(horizon_returns["return_6m_pct"])
                average_volume = float(volume.iloc[:-1].tail(20).mean()) if len(volume) > 1 else 0
                volume_ratio = (
                    float(volume.iloc[-1] / average_volume)
                    if average_volume > 0 and not volume.empty
                    else 0.0
                )
                common = close.index.intersection(volume.index)
                avg_daily_value = (
                    float((close.loc[common] * volume.loc[common]).tail(20).mean())
                    if len(common)
                    else 0.0
                )

                score = 0
                score += 3 if price > ma20 else 0
                score += 3 if price > ma50 else 0
                score += 3 if price > ma200 else 0
                score += 3 if ma50 > ma200 else 0
                score += 3 if 40 <= rsi <= 70 else 0
                score += 4 if macd > macd_signal else 0
                score += 3 if month_return > 0 else 0
                score += 3 if six_month_return > 0 else 0
                score += 3 if squeeze < 0.12 else 0
                score += 2 if volatility < 35 else 0

                atr = returns.tail(14).abs().mean() * price
                target = price + max(atr * 1.8, price * 0.03)
                stop = price - max(atr, price * 0.02)
                action = (
                    "Consider adding" if score >= 24
                    else "Hold and watch" if score >= 14
                    else "Review for exit"
                )
                output.append({
                    "symbol": symbol,
                    "price": price,
                    "today_pct": float((price / close.iloc[-2] - 1) * 100),
                    "month_pct": month_return,
                    "six_month_pct": six_month_return,
                    **horizon_returns,
                    "rsi": float(rsi),
                    "volatility_pct": volatility,
                    "score": score,
                    "action": action,
                    "target_1m": target,
                    "stop_loss": stop,
                    "atr": float(atr),
                    "ma20": ma20,
                    "ma50": ma50,
                    "ma200": ma200,
                    "macd": float(macd),
                    "macd_signal": float(macd_signal),
                    "bollinger_width": squeeze,
                    "volume_ratio": volume_ratio,
                    "avg_daily_value_20d": avg_daily_value,
                    "date": str(close.index[-1].date()),
                })
            except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError):
                continue
    result = pd.DataFrame(output, columns=_ANALYSIS_COLUMNS)
    result.attrs["failed_batches"] = failed_batches
    if strict and failed_batches:
        raise RuntimeError(
            f"Market history could not be retrieved for {failed_batches} stock batch(es)."
        )
    return result


def intraday_metrics(symbols: Iterable[str]) -> pd.DataFrame:
    normalized = tuple(sorted({str(symbol).strip().upper() for symbol in symbols if str(symbol).strip()}))
    if not normalized:
        return pd.DataFrame(columns=["symbol", "price", "vwap", "opening_high", "opening_low", "volume_ratio"])

    output: list[dict[str, float | str]] = []
    for start in range(0, len(normalized), 25):
        batch = normalized[start:start + 25]
        try:
            frame = yf.download(
                [f"{symbol}.NS" for symbol in batch],
                period="1d",
                interval="5m",
                group_by="ticker",
                auto_adjust=True,
                progress=False,
                threads=True,
            )
        except Exception:
            continue

        for symbol in batch:
            try:
                close = _column_series(frame, "Close", symbol)
                high = _column_series(frame, "High", symbol)
                low = _column_series(frame, "Low", symbol)
                volume = _column_series(frame, "Volume", symbol)
                if close.empty or volume.empty:
                    continue
                common = close.index.intersection(high.index).intersection(low.index).intersection(volume.index)
                close, high, low, volume = (
                    series.loc[common].astype(float) for series in (close, high, low, volume)
                )
                typical = (high + low + close) / 3
                total_volume = float(volume.sum())
                vwap = float((typical * volume).sum() / total_volume) if total_volume > 0 else float(close.iloc[-1])
                prior_volume = volume.iloc[:-1].tail(20)
                volume_mean = float(prior_volume.mean()) if not prior_volume.empty else 0.0
                output.append({
                    "symbol": symbol,
                    "price": float(close.iloc[-1]),
                    "vwap": vwap,
                    "opening_high": float(high.head(3).max()),
                    "opening_low": float(low.head(3).min()),
                    "volume_ratio": float(volume.iloc[-1] / volume_mean) if volume_mean > 0 else 0.0,
                })
            except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError):
                continue
    return pd.DataFrame(output)


def latest_stock_prices(symbols: Iterable[str]) -> dict[str, float]:
    normalized = tuple(sorted({str(symbol).strip().upper() for symbol in symbols if str(symbol).strip()}))
    result: dict[str, float] = {}
    for start in range(0, len(normalized), 25):
        batch = normalized[start:start + 25]
        try:
            frame = yf.download(
                [f"{symbol}.NS" for symbol in batch],
                period="5d",
                interval="1d",
                group_by="ticker",
                auto_adjust=True,
                progress=False,
                threads=True,
            )
        except Exception:
            continue
        for symbol in batch:
            close = close_series(frame, symbol)
            if not close.empty and np.isfinite(close.iloc[-1]):
                result[symbol] = float(close.iloc[-1])
    return result


def latest_prices_by_exchange(
    items: Iterable[tuple[str, str]],
) -> dict[tuple[str, str], float]:
    """Fetch latest Yahoo Finance prices batched per exchange (NSE .NS / BSE .BO)."""
    normalized_by_exchange: dict[str, list[str]] = {"NSE": [], "BSE": []}
    seen: set[tuple[str, str]] = set()
    for raw_symbol, raw_exchange in items:
        symbol = str(raw_symbol or "").strip().upper()
        if not symbol:
            continue
        exchange = "BSE" if str(raw_exchange or "NSE").strip().upper() == "BSE" else "NSE"
        key = (symbol, exchange)
        if key not in seen:
            seen.add(key)
            normalized_by_exchange[exchange].append(symbol)

    prices: dict[tuple[str, str], float] = {}
    for exchange, symbols in normalized_by_exchange.items():
        if not symbols:
            continue
        symbols.sort()
        suffix = ".BO" if exchange == "BSE" else ".NS"
        pending = list(symbols)
        for period, interval in (("5d", "5m"), ("5d", "1d")):
            if not pending:
                break
            still_missing: list[str] = []
            for start in range(0, len(pending), 25):
                batch = pending[start:start + 25]
                tickers = [f"{symbol}{suffix}" for symbol in batch]
                try:
                    frame = yf.download(
                        tickers,
                        period=period,
                        interval=interval,
                        group_by="ticker",
                        auto_adjust=True,
                        progress=False,
                        threads=True,
                    )
                except Exception:
                    still_missing.extend(batch)
                    continue
                if not isinstance(frame, pd.DataFrame) or frame.empty:
                    still_missing.extend(batch)
                    continue
                if not isinstance(frame.columns, pd.MultiIndex) and len(batch) > 1:
                    still_missing.extend(batch)
                    continue
                for symbol in batch:
                    ticker = f"{symbol}{suffix}"
                    close = _index_close_series(frame, ticker)
                    if not close.empty and np.isfinite(close.iloc[-1]) and float(close.iloc[-1]) > 0:
                        prices[(symbol, exchange)] = round(float(close.iloc[-1]), 2)
                    else:
                        still_missing.append(symbol)
            pending = still_missing
    return prices


def _index_close_series(frame: pd.DataFrame, ticker: str) -> pd.Series:
    if not isinstance(frame, pd.DataFrame):
        return pd.Series(dtype="float64")
    if isinstance(frame.columns, pd.MultiIndex):
        for column in ((ticker, "Close"), ("Close", ticker)):
            if column in frame.columns:
                values = frame[column]
                if isinstance(values, pd.DataFrame):
                    values = values.iloc[:, 0]
                numeric = pd.to_numeric(values, errors="coerce")
                return numeric[np.isfinite(numeric)].dropna()
        return pd.Series(dtype="float64")
    if "Close" not in frame.columns:
        return pd.Series(dtype="float64")
    values = frame["Close"]
    if isinstance(values, pd.DataFrame):
        values = values.iloc[:, 0]
    numeric = pd.to_numeric(values, errors="coerce")
    return numeric[np.isfinite(numeric)].dropna()


def market_index_quotes() -> dict[str, dict[str, float | str | None]]:
    frame = yf.download(
        list(_MARKET_INDEX_TICKERS.values()),
        period="5d",
        interval="1d",
        group_by="ticker",
        auto_adjust=True,
        progress=False,
        threads=False,
    )
    if not isinstance(frame, pd.DataFrame):
        return {}
    if not isinstance(frame.columns, pd.MultiIndex) and len(_MARKET_INDEX_TICKERS) > 1:
        return {}
    quotes: dict[str, dict[str, float | str | None]] = {}
    for label, ticker in _MARKET_INDEX_TICKERS.items():
        close = _index_close_series(frame, ticker)
        if close.empty or not np.isfinite(close.iloc[-1]):
            continue
        change_pct = None
        if len(close) >= 2 and close.iloc[-2] != 0:
            change_pct = float((close.iloc[-1] / close.iloc[-2] - 1) * 100)
        quotes[label] = {
            "price": float(close.iloc[-1]),
            "change_pct": change_pct,
            "as_of": str(close.index[-1].date()),
        }
    return quotes


def benchmark_metrics() -> dict[str, float | str]:
    frame = yf.download(
        "^NSEI",
        period="1y",
        interval="1d",
        auto_adjust=True,
        progress=False,
        threads=False,
    )
    close = frame["Close"] if "Close" in frame.columns else pd.Series(dtype="float64")
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
    close = close.dropna()
    if len(close) < 50:
        raise RuntimeError("Nifty benchmark history is unavailable.")
    returns = close.pct_change().dropna()
    return {
        "index": "NIFTY 50",
        "price": float(close.iloc[-1]),
        "month_pct": float((close.iloc[-1] / close.iloc[-22] - 1) * 100),
        "six_month_pct": float((close.iloc[-1] / close.iloc[-126] - 1) * 100)
        if len(close) >= 126 else 0.0,
        "above_50d": bool(close.iloc[-1] > close.tail(50).mean()),
        "above_200d": bool(close.iloc[-1] > close.tail(200).mean())
        if len(close) >= 200 else False,
        "volatility_pct": float(returns.tail(63).std() * np.sqrt(252) * 100),
        "date": str(close.index[-1].date()),
    }


CURATED_TOP_STOCK_UNIVERSE = (
    "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "SBIN", "BHARTIARTL",
    "ITC", "LT", "KOTAKBANK", "AXISBANK", "HINDUNILVR", "BAJFINANCE", "MARUTI",
    "M&M", "SUNPHARMA", "TITAN", "NTPC", "POWERGRID", "ULTRACEMCO", "ASIANPAINT",
    "HCLTECH", "WIPRO", "TECHM", "ADANIPORTS", "TATACONSUM", "TATASTEEL",
    "JSWSTEEL", "COALINDIA", "ONGC", "BPCL", "IOC", "GRASIM", "EICHERMOT",
    "HEROMOTOCO", "BAJAJ-AUTO", "CIPLA", "DRREDDY", "DIVISLAB", "APOLLOHOSP",
    "BRITANNIA", "NESTLEIND", "SBILIFE", "HDFCLIFE", "BAJAJFINSV", "TRENT",
    "BEL", "HAL", "SIEMENS", "ABB", "DLF", "CHOLAFIN", "BANKBARODA", "PNB",
    "CANBK", "INDIGO", "PFC", "RECLTD", "NHPC", "IRCTC",
)

_SECTOR_INDICES = {
    "NIFTY Bank": "^NSEBANK",
    "NIFTY IT": "^CNXIT",
    "NIFTY Auto": "^CNXAUTO",
    "NIFTY Pharma": "^CNXPHARMA",
    "NIFTY FMCG": "^CNXFMCG",
    "NIFTY Metal": "^CNXMETAL",
    "NIFTY Energy": "^CNXENERGY",
    "NIFTY Realty": "^CNXREALTY",
    "NIFTY Infra": "^CNXINFRA",
    "NIFTY PSU Bank": "^CNXPSUBANK",
}

SECTOR_BASKETS: dict[str, dict[str, Any]] = {
    "Energy & Power": {
        "icon": "bolt",
        "accent": "#F59E0B",
        "bg": "#FFFBEB",
        "stocks": [
            ("NTPC", "NTPC Limited", "Leading thermal & expanding renewables capacity"),
            ("POWERGRID", "Power Grid Corporation", "Core national transmission utility with steady cash flows"),
            ("TATAPOWER", "Tata Power Company", "Integrated utility scaling solar & EV charging"),
            ("ADANIPOWER", "Adani Power Limited", "Large private thermal power generator"),
            ("JSWENERGY", "JSW Energy Limited", "Diversified power producer pivoting to green energy"),
            ("TORNTPOWER", "Torrent Power Limited", "Strong distribution & generation utility franchise"),
            ("CESC", "CESC Limited", "Integrated power utility serving Kolkata & circles"),
            ("IEX", "Indian Energy Exchange", "Dominant automated electricity trading platform"),
            ("NLCINDIA", "NLC India Limited", "Lignite power & growing solar capacity PSU"),
            ("RELIANCE", "Reliance Industries", "Diversified energy, refining & new-energy giant"),
        ],
    },
    "PSU": {
        "icon": "account_balance",
        "accent": "#0284C7",
        "bg": "#F0F9FF",
        "stocks": [
            ("SBIN", "State Bank of India", "India's largest public-sector lender"),
            ("COALINDIA", "Coal India Limited", "Domestic fuel supplier with strong dividend history"),
            ("ONGC", "Oil & Natural Gas Corp", "Major upstream energy producer"),
            ("BPCL", "Bharat Petroleum Corp", "Large refining and marketing PSU"),
            ("BHEL", "Bharat Heavy Electricals", "Heavy engineering & power equipment order book"),
            ("IOC", "Indian Oil Corporation", "Largest Indian downstream refining & fuel network"),
            ("GAIL", "GAIL (India) Limited", "National natural gas transmission & marketing PSU"),
            ("SAIL", "Steel Authority of India", "Integrated state-owned steel manufacturer"),
            ("PFC", "Power Finance Corp", "Key lender financing Indian power infrastructure"),
            ("RECLTD", "REC Limited", "Power & clean-energy project financing PSU"),
        ],
    },
    "Defence": {
        "icon": "shield",
        "accent": "#4F46E5",
        "bg": "#EEF2FF",
        "stocks": [
            ("HAL", "Hindustan Aeronautics", "Aerospace & defence aircraft manufacturer"),
            ("BEL", "Bharat Electronics", "Defence electronics, radar & avionics leader"),
            ("MAZDOCK", "Mazagon Dock Shipbuilders", "Submarine & naval warship builder"),
            ("COCHINSHIP", "Cochin Shipyard Limited", "Naval defence shipbuilding & repair"),
            ("BDL", "Bharat Dynamics Limited", "Guided missile systems manufacturer"),
            ("GRSE", "Garden Reach Shipbuilders", "Frigates, corvettes & patrol vessel builder"),
            ("BEML", "BEML Limited", "Defence mobility, rail & heavy equipment PSU"),
            ("DATAPATTNS", "Data Patterns (India)", "Indigenous defence radar & electronic systems"),
            ("PARAS", "Paras Defence & Space", "Defence optics, electronics & space engineering"),
            ("ASTRAMICRO", "Astra Microwave Products", "RF & microwave subsystems for missiles & radar"),
        ],
    },
    "Banking & Financial Services": {
        "icon": "payments",
        "accent": "#0EA5E9",
        "bg": "#F0F9FF",
        "stocks": [
            ("HDFCBANK", "HDFC Bank Limited", "Largest private bank with diversified loan book"),
            ("ICICIBANK", "ICICI Bank Limited", "Strong retail & corporate banking franchise"),
            ("KOTAKBANK", "Kotak Mahindra Bank", "Well-capitalized private banking & wealth group"),
            ("AXISBANK", "Axis Bank Limited", "Large retail & digital banking network"),
            ("BAJFINANCE", "Bajaj Finance Limited", "Leading consumer NBFC & digital lender"),
            ("BAJAJFINSV", "Bajaj Finserv Limited", "Diversified lending, insurance & wealth holding"),
            ("INDUSINDBK", "IndusInd Bank Limited", "Vehicle, microfinance & commercial private bank"),
            ("CHOLAFIN", "Cholamandalam Investment", "Strong vehicle & home-equity NBFC franchise"),
            ("JIOFIN", "Jio Financial Services", "Emerging digital lending & asset-management platform"),
            ("SBILIFE", "SBI Life Insurance", "Leading private-sector life insurer with bancassurance"),
        ],
    },
    "IT & Technology": {
        "icon": "memory",
        "accent": "#2563EB",
        "bg": "#EFF6FF",
        "stocks": [
            ("TCS", "Tata Consultancy Services", "Global IT services bellwether with strong margins"),
            ("INFY", "Infosys Limited", "Enterprise digital & cloud transformation leader"),
            ("HCLTECH", "HCL Technologies", "Strong ER&D, cloud & software services mix"),
            ("WIPRO", "Wipro Limited", "Global consulting & IT modernization provider"),
            ("TECHM", "Tech Mahindra Limited", "Telecom & enterprise IT services specialist"),
            ("OFSS", "Oracle Financial Services", "Global banking software & products leader"),
            ("PERSISTENT", "Persistent Systems", "Fast-growing digital engineering & cloud IT"),
            ("COFORGE", "Coforge Limited", "BFSI, travel & insurance focused IT services"),
            ("MPHASIS", "Mphasis Limited", "Cloud & cognitive enterprise IT solutions"),
            ("LTTS", "L&T Technology Services", "Pure-play ER&D across auto, industrial & medical"),
        ],
    },
    "Infrastructure": {
        "icon": "domain",
        "accent": "#0891B2",
        "bg": "#ECFEFF",
        "stocks": [
            ("LT", "Larsen & Toubro", "Premier EPC, infrastructure & engineering conglomerate"),
            ("ADANIPORTS", "Adani Ports & SEZ", "Largest private ports & logistics operator"),
            ("IRB", "IRB Infrastructure", "Major highway developer & BOT/HAM operator"),
            ("NCC", "NCC Limited", "Diversified buildings, roads & water EPC contractor"),
            ("GMRAIRPORT", "GMR Airports Limited", "Leading private airport infrastructure operator"),
            ("KEC", "KEC International", "Power T&D, civil & railway EPC specialist"),
            ("KPIL", "Kalpataru Projects Intl", "Transmission, oil/gas & urban infra EPC leader"),
            ("PNCINFRA", "PNC Infratech Limited", "Highways, airport runways & water EPC player"),
            ("ENGINERSIN", "Engineers India Limited", "Refinery & energy infrastructure engineering PSU"),
            ("NBCC", "NBCC (India) Limited", "Major urban redevelopment & civil infra PSU"),
        ],
    },
    "Railway": {
        "icon": "train",
        "accent": "#7C3AED",
        "bg": "#F5F3FF",
        "stocks": [
            ("IRCTC", "IRCTC Limited", "Ticketing, catering & tourism monopoly platform"),
            ("IRFC", "Indian Railway Finance", "Dedicated financing arm for Indian Railways"),
            ("RVNL", "Rail Vikas Nigam", "Key rail track & electrification execution PSU"),
            ("CONCOR", "Container Corp of India", "Intermodal rail freight & logistics leader"),
            ("RAILTEL", "RailTel Corporation", "Railways broadband & telecom infrastructure PSU"),
            ("IRCON", "Ircon International", "Railways, highways & turnkey engineering PSU"),
            ("RITES", "RITES Limited", "Transport consultancy, leasing & export PSU"),
            ("TITAGARH", "Titagarh Rail Systems", "Freight wagons & metro coach manufacturer"),
            ("TEXRAIL", "Texmaco Rail & Engg", "Rolling stock, wagons & rail EPC specialist"),
            ("BEML", "BEML Limited", "Metro trainsets & rail coach manufacturing PSU"),
        ],
    },
    "Automobile & EV": {
        "icon": "directions_car",
        "accent": "#E11D48",
        "bg": "#FFF1F2",
        "stocks": [
            ("MARUTI", "Maruti Suzuki India", "Market leader in passenger vehicles"),
            ("M&M", "Mahindra & Mahindra", "Strong SUV, tractor & growing EV portfolio"),
            ("BAJAJ-AUTO", "Bajaj Auto Limited", "Leading 2W/3W exporter & Chetak EV maker"),
            ("EICHERMOT", "Eicher Motors Limited", "Royal Enfield & commercial vehicles franchise"),
            ("OLECTRA", "Olectra Greentech", "Electric bus & green mobility manufacturer"),
            ("HEROMOTOCO", "Hero MotoCorp Limited", "Largest two-wheeler maker scaling Vida EVs"),
            ("TVSMOTOR", "TVS Motor Company", "Fast-growing 2W & iQube electric scooter leader"),
            ("ASHOKLEY", "Ashok Leyland Limited", "Major commercial vehicle & Switch EV bus maker"),
            ("SONACOMS", "Sona BLW Precision", "Global EV drivetrain & differential supplier"),
            ("MOTHERSON", "Samvardhana Motherson", "Global automotive wiring & EV components leader"),
        ],
    },
    "Healthcare & Pharmaceuticals": {
        "icon": "medical_services",
        "accent": "#059669",
        "bg": "#ECFDF5",
        "stocks": [
            ("SUNPHARMA", "Sun Pharmaceutical", "India's largest specialty & generics pharma"),
            ("CIPLA", "Cipla Limited", "Strong respiratory & domestic formulation mix"),
            ("DRREDDY", "Dr. Reddy's Labs", "Global generics & complex injectables player"),
            ("DIVISLAB", "Divi's Laboratories", "Leading API & custom synthesis exporter"),
            ("APOLLOHOSP", "Apollo Hospitals", "Premier hospital chain & digital health network"),
            ("LUPIN", "Lupin Limited", "Large US/India generics & complex respiratory"),
            ("AUROPHARMA", "Aurobindo Pharma", "Diversified US/EU generics & injectables maker"),
            ("TORNTPHARM", "Torrent Pharmaceuticals", "High-margin chronic & branded domestic pharma"),
            ("MAXHEALTH", "Max Healthcare Institute", "Leading metro hospital operator with strong ARPOB"),
            ("ALKEM", "Alkem Laboratories", "Strong domestic anti-infectives & acute brands"),
        ],
    },
    "FMCG": {
        "icon": "shopping_basket",
        "accent": "#D97706",
        "bg": "#FFFBEB",
        "stocks": [
            ("HINDUNILVR", "Hindustan Unilever", "Wide rural & urban household brands reach"),
            ("ITC", "ITC Limited", "Diversified FMCG, hotels, paper & cash flows"),
            ("NESTLEIND", "Nestlé India Limited", "High-margin packaged foods & nutrition leader"),
            ("BRITANNIA", "Britannia Industries", "Iconic bakery & dairy FMCG franchise"),
            ("TATACONSUM", "Tata Consumer Products", "Tea, coffee, salt & fast-growing foods brand"),
            ("DABUR", "Dabur India Limited", "Leading ayurvedic, personal care & juice brand"),
            ("MARICO", "Marico Limited", "Hair care, edible oils & foods FMCG leader"),
            ("GODREJCP", "Godrej Consumer Products", "Household insecticides & personal care leader"),
            ("COLPAL", "Colgate-Palmolive (India)", "Oral care market leader with high ROCE"),
            ("VBL", "Varun Beverages Limited", "Fast-growing PepsiCo bottling & beverage network"),
        ],
    },
    "Metal & Mining": {
        "icon": "hardware",
        "accent": "#475569",
        "bg": "#F8FAFC",
        "stocks": [
            ("TATASTEEL", "Tata Steel Limited", "Integrated domestic & European steelmaker"),
            ("JSWSTEEL", "JSW Steel Limited", "Largest Indian steel producer by capacity"),
            ("HINDALCO", "Hindalco Industries", "Global aluminium & copper producer (Novelis)"),
            ("VEDL", "Vedanta Limited", "Diversified metals, zinc & oil/gas resources"),
            ("NMDC", "NMDC Limited", "India's largest iron ore mining PSU"),
            ("JINDALSTEL", "Jindal Steel & Power", "Integrated steelmaker with strong cost curve"),
            ("NATIONALUM", "National Aluminium Co", "Low-cost integrated bauxite & alumina PSU"),
            ("HINDZINC", "Hindustan Zinc Limited", "Global top zinc, lead & silver producer"),
            ("SAIL", "Steel Authority of India", "Major state-owned integrated steel capacity"),
            ("COALINDIA", "Coal India Limited", "Core domestic mining & thermal fuel supplier"),
        ],
    },
    "Renewable Energy": {
        "icon": "eco",
        "accent": "#16A34A",
        "bg": "#F0FDF4",
        "stocks": [
            ("ADANIGREEN", "Adani Green Energy", "Large utility-scale solar & wind developer"),
            ("SUZLON", "Suzlon Energy Limited", "Leading domestic wind turbine OEM"),
            ("INOXWIND", "Inox Wind Limited", "Integrated wind energy solutions provider"),
            ("NHPC", "NHPC Limited", "Hydropower & expanding solar generation PSU"),
            ("SJVN", "SJVN Limited", "Hydro, solar & wind green power PSU"),
            ("NTPCGREEN", "NTPC Green Energy", "Pure-play renewable power subsidiary of NTPC"),
            ("KPIGREEN", "KPI Green Energy", "Solar & hybrid captive power developer"),
            ("IREDA", "IREDA Limited", "Dedicated green energy project financing PSU"),
            ("TATAPOWER", "Tata Power Company", "Large solar EPC, rooftop & clean generation mix"),
            ("JSWENERGY", "JSW Energy Limited", "Expanding wind, solar & hydro storage portfolio"),
        ],
    },
}

SECTOR_TOP_5_BASKETS: dict[str, dict[str, Any]] = {
    name: {**meta, "stocks": meta["stocks"][:5]}
    for name, meta in SECTOR_BASKETS.items()
}

SYMBOL_TO_SECTOR: dict[str, str] = {}
COMPANY_DISPLAY_NAMES: dict[str, str] = {}
for _sector_name, _meta in SECTOR_BASKETS.items():
    for _sym, _company_name, _ in _meta["stocks"]:
        SYMBOL_TO_SECTOR.setdefault(_sym, _sector_name)
        COMPANY_DISPLAY_NAMES.setdefault(_sym, _company_name)

CURATED_MUTUAL_FUND_TARGETS = (
    # Equity funds
    ("Parag Parikh Flexi Cap Fund", "Flexi Cap"),
    ("HDFC Flexi Cap Fund", "Flexi Cap"),
    ("Quant Flexi Cap Fund", "Flexi Cap"),
    ("HDFC Mid Cap Fund", "Mid Cap"),
    ("Motilal Oswal Large and Midcap Fund", "Large & Mid Cap"),
    ("Nippon India Small Cap Fund", "Small Cap"),
    ("Quant Small Cap Fund", "Small Cap"),
    ("SBI Small Cap Fund", "Small Cap"),
    ("UTI Nifty 50 Index Fund", "Index"),
    ("ICICI Prudential Large Cap Fund", "Large Cap"),
    ("Nippon India Large Cap Fund", "Large Cap"),
    ("Mirae Asset Large & Midcap Fund", "Large & Mid Cap"),
    ("Kotak Mid Cap Fund", "Mid Cap"),
    ("SBI Contra Fund", "Contra"),
    ("ICICI Prudential Nifty Next 50 Index Fund", "Index"),
    ("HDFC Nifty 50 Index Fund", "Index"),
    ("Axis Large Cap Fund", "Large Cap"),
    ("DSP Midcap Fund", "Mid Cap"),
    # Debt funds
    ("HDFC Corporate Bond Fund", "Corporate Bond"),
    ("ICICI Prudential Corporate Bond Fund", "Corporate Bond"),
    ("SBI Gilt Fund", "Gilt"),
    ("Nippon India Liquid Fund", "Liquid"),
    # Hybrid funds
    ("HDFC Balanced Advantage Fund", "Balanced Advantage"),
    ("Mirae Asset Aggressive Hybrid Fund", "Aggressive Hybrid"),
    ("Parag Parikh Conservative Hybrid Fund", "Conservative Hybrid"),
    ("SBI Equity Savings Fund", "Equity Savings"),
)

_MF_BROAD_GROUP = {
    "Flexi Cap": "Equity",
    "Mid Cap": "Equity",
    "Small Cap": "Equity",
    "Large Cap": "Equity",
    "Large & Mid Cap": "Equity",
    "Contra": "Equity",
    "Index": "Equity",
    "Corporate Bond": "Debt",
    "Gilt": "Debt",
    "Liquid": "Debt",
    "Balanced Advantage": "Hybrid",
    "Aggressive Hybrid": "Hybrid",
    "Conservative Hybrid": "Hybrid",
    "Equity Savings": "Hybrid",
}


def format_market_cap_inr(value: float | None) -> str:
    """Format an INR market cap into readable Cr / L Cr notation."""
    if value is None:
        return "N/A"
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return "N/A"
    if not np.isfinite(numeric) or numeric <= 0:
        return "N/A"
    crores = numeric / 1e7
    if crores >= 1e5:
        return f"₹{crores / 1e5:,.2f} L Cr"
    if crores >= 1:
        return f"₹{crores:,.0f} Cr"
    return f"₹{numeric:,.0f}"


def stock_market_caps(symbols: Iterable[str]) -> dict[str, float | None]:
    """Fetch INR market cap per NSE symbol via Yahoo Finance fast_info."""
    normalized = tuple(sorted({str(s).strip().upper() for s in symbols if str(s).strip()}))
    caps: dict[str, float | None] = {}
    for symbol in normalized:
        try:
            ticker = yf.Ticker(f"{symbol}.NS")
            fast_info = getattr(ticker, "fast_info", None)
            cap = None
            if fast_info is not None:
                if hasattr(fast_info, "get"):
                    cap = fast_info.get("market_cap") or fast_info.get("marketCap")
                if cap is None:
                    cap = getattr(fast_info, "market_cap", None)
            cap_val = float(cap) if cap is not None else None
            caps[symbol] = cap_val if (cap_val is not None and np.isfinite(cap_val) and cap_val > 0) else None
        except Exception:
            caps[symbol] = None
    return caps


def quick_quote_table(symbols: Iterable[str]) -> dict[str, dict[str, float | str | None]]:
    """Fetch latest daily close, 1D % change, and data date for NSE symbols in batches."""
    normalized = tuple(sorted({str(s).strip().upper() for s in symbols if str(s).strip()}))
    quotes: dict[str, dict[str, float | str | None]] = {}
    if not normalized:
        return quotes
    batch_size = 30
    for start in range(0, len(normalized), batch_size):
        batch = normalized[start:start + batch_size]
        try:
            frame = yf.download(
                [f"{symbol}.NS" for symbol in batch],
                period="5d",
                interval="1d",
                group_by="ticker",
                auto_adjust=True,
                progress=False,
                threads=True,
            )
        except Exception:
            continue
        if not isinstance(frame, pd.DataFrame) or frame.empty:
            continue
        for symbol in batch:
            close = close_series(frame, symbol)
            if close.empty or not np.isfinite(close.iloc[-1]):
                continue
            price = float(close.iloc[-1])
            change_pct = None
            if len(close) >= 2 and float(close.iloc[-2]) != 0:
                change_pct = float((price / float(close.iloc[-2]) - 1) * 100)
            quotes[symbol] = {
                "price": price,
                "change_pct": change_pct,
                "as_of": str(close.index[-1].date()),
            }
    return quotes


def enrich_stock_recommendations(
    frame: pd.DataFrame,
    market_caps: dict[str, float | None] | None = None,
) -> pd.DataFrame:
    """Compute explainable multi-factor targets, stop-loss, hold days, confidence, and rationale."""
    if frame is None or frame.empty:
        return pd.DataFrame()

    cap_lookup = {str(k).upper(): v for k, v in (market_caps or {}).items()}
    enriched_rows: list[dict[str, Any]] = []
    for record in frame.to_dict(orient="records"):
        price = float(record.get("price") or 0.0)
        if not np.isfinite(price) or price <= 0:
            continue
        sym_key = str(record.get("symbol") or "").strip().upper()
        cap_value = cap_lookup.get(sym_key, record.get("market_cap"))

        ma20 = float(record.get("ma20") or price)
        ma50 = float(record.get("ma50") or price)
        ma200 = float(record.get("ma200") or price)
        rsi = float(record.get("rsi") or 50.0)
        macd = float(record.get("macd") or 0.0)
        macd_signal = float(record.get("macd_signal") or 0.0)
        volatility = float(record.get("volatility_pct") or 25.0)
        squeeze = float(record.get("bollinger_width") or 0.15)
        volume_ratio = float(record.get("volume_ratio") or 1.0)
        ret_1m = float(record.get("return_1m_pct") if pd.notna(record.get("return_1m_pct")) else record.get("month_pct") or 0.0)
        ret_3m = float(record.get("return_3m_pct") if pd.notna(record.get("return_3m_pct")) else ret_1m)
        ret_6m = float(record.get("return_6m_pct") if pd.notna(record.get("return_6m_pct")) else record.get("six_month_pct") or 0.0)
        ret_1y_raw = record.get("return_1y_pct")
        ret_1y = float(ret_1y_raw) if pd.notna(ret_1y_raw) else None
        atr = float(record.get("atr") or (price * 0.02))
        base_score = float(record.get("score") or 0.0)

        # Evaluate 12 transparent factors (0..100 confidence)
        points = 0.0
        reasons: list[str] = []
        if price > ma20:
            points += 9
        if price > ma50:
            points += 10
        if price > ma200:
            points += 12
        if price > ma20 and price > ma50 and price > ma200:
            reasons.append("Trading above MA20/50/200")
        elif price > ma50 and price > ma200:
            reasons.append("Above MA50 & MA200")
        if ma50 > ma200:
            points += 10
            reasons.append("Golden trend (MA50 > MA200)")
        if 45 <= rsi <= 68:
            points += 10
            reasons.append(f"Healthy RSI ({rsi:.0f})")
        elif 40 <= rsi < 45:
            points += 5
        if macd > macd_signal:
            points += 12
            reasons.append("Bullish MACD crossover")
        if ret_1m > 0:
            points += 7
            reasons.append(f"1M +{ret_1m:.1f}%")
        if ret_3m > 0:
            points += 6
        if ret_6m > 0:
            points += 8
            reasons.append(f"6M +{ret_6m:.1f}%")
        if ret_1y is not None and ret_1y > 10:
            points += 6
        if squeeze < 0.12:
            points += 5
            reasons.append("Tight Bollinger squeeze")
        if volatility < 30:
            points += 5
        if volume_ratio >= 1.2:
            points += 5
            reasons.append(f"Volume {volume_ratio:.1f}x avg")

        confidence_pct = float(max(10.0, min(95.0, round(points, 1))))

        # Factor-scaled upside: stronger multi-factor confirmation & lower volatility
        # earn a wider, longer-horizon target estimate (clearly labeled informational).
        atr_pct = atr / price if price else 0.02
        if confidence_pct >= 78:
            atr_mult = 3.2
            min_upside_pct = 9.0
            hold_days = "30–60 days" if squeeze < 0.12 or volume_ratio >= 1.2 else "60–90 days"
            signal = "Strong setup"
        elif confidence_pct >= 62:
            atr_mult = 2.4
            min_upside_pct = 6.0
            hold_days = "45–90 days"
            signal = "Consider"
        elif confidence_pct >= 45:
            atr_mult = 1.8
            min_upside_pct = 4.0
            hold_days = "60–120 days"
            signal = "Watch"
        else:
            atr_mult = 1.4
            min_upside_pct = 2.5
            hold_days = "Wait / Avoid"
            signal = "Avoid"

        # Cap extreme volatility distortion while rewarding high-factor setups
        expected_upside_pct = max(min_upside_pct, min(28.0, atr_pct * atr_mult * 100.0 + (confidence_pct - 40.0) * 0.12))
        stop_loss_pct = max(2.5, min(10.0, atr_pct * 1.4 * 100.0))

        target_price = price * (1.0 + expected_upside_pct / 100.0)
        stop_loss = price * (1.0 - stop_loss_pct / 100.0)
        risk_amount = max(price - stop_loss, 1e-6)
        risk_reward = (target_price - price) / risk_amount

        if not reasons:
            reasons.append("Weak trend alignment; monitor for confirmation")

        enriched_rows.append({
            **record,
            "company_name": COMPANY_DISPLAY_NAMES.get(sym_key, sym_key),
            "sector": SYMBOL_TO_SECTOR.get(sym_key, "Diversified"),
            "market_cap": cap_value,
            "market_cap_display": format_market_cap_inr(cap_value),
            "score": base_score,
            "confidence_pct": round(confidence_pct, 1),
            "signal": signal,
            "target_price": round(target_price, 2),
            "stop_loss": round(stop_loss, 2),
            "expected_upside_pct": round(expected_upside_pct, 2),
            "risk_pct": round(stop_loss_pct, 2),
            "risk_reward": round(risk_reward, 2),
            "hold_days": hold_days,
            "why_choose": "; ".join(reasons[:5]),
        })

    result = pd.DataFrame(enriched_rows)
    if not result.empty:
        result = result.sort_values(
            ["confidence_pct", "score", "expected_upside_pct", "return_6m_pct"],
            ascending=[False, False, False, False],
        ).reset_index(drop=True)
        result.insert(0, "rank", range(1, len(result) + 1))
    return result


def sector_index_performance() -> pd.DataFrame:
    """Fetch live NSE sector index returns and trend status from Yahoo Finance."""
    frame = yf.download(
        list(_SECTOR_INDICES.values()),
        period="6mo",
        interval="1d",
        group_by="ticker",
        auto_adjust=True,
        progress=False,
        threads=False,
    )
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return pd.DataFrame()
    if not isinstance(frame.columns, pd.MultiIndex) and len(_SECTOR_INDICES) > 1:
        return pd.DataFrame()

    rows: list[dict[str, Any]] = []
    for sector_name, ticker in _SECTOR_INDICES.items():
        close = _index_close_series(frame, ticker)
        if len(close) < 2:
            continue
        latest = float(close.iloc[-1])
        ret_1d = float((latest / close.iloc[-2] - 1) * 100) if close.iloc[-2] else 0.0
        ret_1m = float((latest / close.iloc[-22] - 1) * 100) if len(close) >= 22 and close.iloc[-22] else None
        ret_3m = float((latest / close.iloc[-64] - 1) * 100) if len(close) >= 64 and close.iloc[-64] else None
        ma20 = float(close.tail(20).mean())
        ma50 = float(close.tail(50).mean()) if len(close) >= 50 else ma20
        trend = (
            "Bullish" if latest > ma20 and latest > ma50
            else "Bearish" if latest < ma20 and latest < ma50
            else "Neutral"
        )
        rows.append({
            "Sector": sector_name,
            "Level": round(latest, 2),
            "1D %": round(ret_1d, 2),
            "1M %": round(ret_1m, 2) if ret_1m is not None else None,
            "3M %": round(ret_3m, 2) if ret_3m is not None else None,
            "Trend": trend,
            "As of": str(close.index[-1].date()),
        })
    result = pd.DataFrame(rows)
    if not result.empty and "1M %" in result.columns:
        result = result.sort_values("1M %", ascending=False, na_position="last").reset_index(drop=True)
    return result


def match_direct_growth_scheme(schemes: pd.DataFrame, target_name: str) -> tuple[str, str] | None:
    """Resolve a curated fund name strictly to a Direct Plan Growth MFAPI scheme."""
    if schemes is None or schemes.empty or not {"code", "name"}.issubset(schemes.columns):
        return None
    base_key = re.sub(r"[^a-z0-9]", "", target_name.lower().replace("fund", ""))
    candidates: list[tuple[int, str, str]] = []
    for row in schemes.itertuples(index=False):
        name = str(getattr(row, "name", "")).strip()
        code = str(getattr(row, "code", "")).strip()
        lower = name.lower()
        if not code or not name:
            continue
        if "direct" not in lower or "growth" not in lower:
            continue
        if any(bad in lower for bad in ("idcw", "dividend", "payout", "reinvestment", "bonus", "regular", "segregated")):
            continue
        cand_key = re.sub(r"[^a-z0-9]", "", lower.replace("directplan", "").replace("direct", "").replace("growthoption", "").replace("growth", "").replace("plan", "").replace("fund", ""))
        if base_key in cand_key or cand_key == base_key:
            # Prefer exact shortest canonical name
            candidates.append((len(cand_key) - len(base_key), code, name))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (abs(item[0]), len(item[2])))
    return candidates[0][1], candidates[0][2]


def _mf_risk_level(broad_category: str, category: str, vol_pct: float) -> str:
    if broad_category == "Debt":
        return "Low" if category == "Liquid" or vol_pct < 2.0 else "Moderate"
    if broad_category == "Hybrid":
        if category in {"Conservative Hybrid", "Equity Savings"} or vol_pct < 8.0:
            return "Moderate"
        return "Moderate-High"
    if category in {"Small Cap", "Mid Cap"} or vol_pct >= 18.0:
        return "High"
    return "Moderate-High"


def rank_top_mutual_funds(
    schemes: pd.DataFrame,
    nav_fetcher,
    limit: int | None = None,
) -> pd.DataFrame:
    """Score and rank curated Direct Growth mutual funds using real MFAPI NAV history."""
    rows: list[dict[str, Any]] = []
    seen_codes: set[str] = set()
    for target_name, category in CURATED_MUTUAL_FUND_TARGETS:
        matched = match_direct_growth_scheme(schemes, target_name)
        if not matched:
            continue
        code, official_name = matched
        if code in seen_codes:
            continue
        seen_codes.add(code)
        try:
            nav_data, _ = nav_fetcher(code)
        except Exception:
            continue
        if nav_data is None or nav_data.empty or len(nav_data) < 60:
            continue

        nav_data = nav_data.sort_values("date")
        latest_nav = float(nav_data["nav"].iloc[-1])
        latest_date = nav_data["date"].iloc[-1]
        if not np.isfinite(latest_nav) or latest_nav <= 0:
            continue

        def _ret(months: int) -> float | None:
            cutoff = latest_date - pd.DateOffset(months=months)
            earlier = nav_data[nav_data["date"] <= cutoff]
            if earlier.empty:
                return None
            basis = float(earlier["nav"].iloc[-1])
            return (latest_nav / basis - 1) * 100 if basis > 0 else None

        ret_1m = _ret(1)
        ret_3m = _ret(3)
        ret_6m = _ret(6)
        ret_1y = _ret(12)
        ret_3y_abs = _ret(36)
        cagr_3y = (
            ((1 + ret_3y_abs / 100.0) ** (1 / 3) - 1) * 100
            if ret_3y_abs is not None and ret_3y_abs > -100 else None
        )

        daily_ret = nav_data["nav"].pct_change().dropna().tail(252)
        vol_pct = float(daily_ret.std() * np.sqrt(252) * 100) if not daily_ret.empty else 15.0
        rolling_window = nav_data["nav"].tail(252)
        drawdown = float(((rolling_window / rolling_window.cummax()) - 1).min() * 100) if not rolling_window.empty else 0.0
        broad_category = _MF_BROAD_GROUP.get(category, "Equity")
        risk_level = _mf_risk_level(broad_category, category, vol_pct)

        # Risk-adjusted multi-factor score (0..95) tailored by broad category
        score = 35.0
        reasons: list[str] = []
        if ret_1y is not None:
            weight_1y = 1.6 if broad_category == "Debt" else 0.7
            score += max(-15.0, min(20.0, ret_1y * weight_1y))
            reasons.append(f"1Y {ret_1y:+.1f}%")
        if cagr_3y is not None:
            weight_3y = 1.8 if broad_category == "Debt" else 0.85
            score += max(-10.0, min(20.0, cagr_3y * weight_3y))
            reasons.append(f"3Y CAGR {cagr_3y:+.1f}%")
        if ret_6m is not None and ret_6m > 0:
            score += min(10.0, ret_6m * (0.9 if broad_category == "Debt" else 0.45))
        if broad_category == "Debt":
            if vol_pct < 3.5:
                score += 10
                reasons.append(f"Low vol ({vol_pct:.1f}%)")
            if drawdown > -3:
                score += 7
                reasons.append(f"1Y max DD {drawdown:.1f}%")
        else:
            if vol_pct < 18:
                score += 8
                reasons.append(f"Controlled vol ({vol_pct:.1f}%)")
            elif vol_pct > 25:
                score -= 5
            if drawdown > -12:
                score += 5
                reasons.append(f"1Y max DD {drawdown:.1f}%")
        confidence_pct = round(max(15.0, min(95.0, score)), 1)

        # Conservative blended annual projection capped by asset class
        hist_annual = (
            (cagr_3y * 0.6 + (ret_1y if ret_1y is not None else cagr_3y) * 0.4)
            if cagr_3y is not None
            else (ret_1y if ret_1y is not None else (6.5 if broad_category == "Debt" else 10.0))
        )
        if broad_category == "Debt":
            est_1y_pct = round(max(4.5, min(9.5, hist_annual * 0.9)), 2)
            review_dd = max(2.0, min(6.0, abs(drawdown) * 1.2 + 1.0))
        elif broad_category == "Hybrid":
            est_1y_pct = round(max(5.5, min(16.0, hist_annual * 0.8)), 2)
            review_dd = max(5.0, min(12.0, abs(drawdown) * 0.85))
        else:
            est_1y_pct = round(max(6.0, min(24.0, hist_annual * 0.75)), 2)
            review_dd = max(8.0, min(18.0, abs(drawdown) * 0.8))

        target_1y_nav = round(latest_nav * (1.0 + est_1y_pct / 100.0), 2)
        review_nav = round(latest_nav * (1.0 - review_dd / 100.0), 2)
        hold_horizon = (
            "1–12 months" if category == "Liquid"
            else "1–3 years" if broad_category == "Debt"
            else "2–3 years" if category in {"Conservative Hybrid", "Equity Savings"}
            else "3–5 years (SIP)" if broad_category == "Hybrid" or category in {"Flexi Cap", "Large & Mid Cap", "Contra"}
            else "5+ years (SIP)" if category in {"Small Cap", "Mid Cap"}
            else "3+ years"
        )

        rows.append({
            "Scheme": official_name,
            "Code": code,
            "Broad Category": broad_category,
            "Category": category,
            "Risk": risk_level,
            "Expense Ratio": "Check AMC / Groww",
            "NAV (₹)": round(latest_nav, 2),
            "Target 1Y (₹)": target_1y_nav,
            "Review Stop (₹)": review_nav,
            "Est. 1Y %": est_1y_pct,
            "1M %": round(ret_1m, 2) if ret_1m is not None else None,
            "3M %": round(ret_3m, 2) if ret_3m is not None else None,
            "6M %": round(ret_6m, 2) if ret_6m is not None else None,
            "1Y %": round(ret_1y, 2) if ret_1y is not None else None,
            "3Y CAGR %": round(cagr_3y, 2) if cagr_3y is not None else None,
            "Vol %": round(vol_pct, 2),
            "Max DD %": round(drawdown, 2),
            "Hold period": hold_horizon,
            "Confidence %": confidence_pct,
            "Why choose": "; ".join(reasons) or "Direct Growth option; verify mandate & expense ratio",
            "As of": f"{latest_date:%Y-%m-%d}",
        })

    result = pd.DataFrame(rows)
    if not result.empty:
        result = result.sort_values(
            ["Confidence %", "3Y CAGR %", "1Y %"],
            ascending=[False, False, False],
            na_position="last",
        ).reset_index(drop=True)
        if limit is not None:
            result = result.head(int(limit)).reset_index(drop=True)
        result.insert(0, "Rank", range(1, len(result) + 1))
    return result
