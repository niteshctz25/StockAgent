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

CURATED_MUTUAL_FUND_TARGETS = (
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
)


def enrich_stock_recommendations(frame: pd.DataFrame) -> pd.DataFrame:
    """Compute explainable multi-factor targets, stop-loss, hold days, confidence, and rationale."""
    if frame is None or frame.empty:
        return pd.DataFrame()

    enriched_rows: list[dict[str, Any]] = []
    for record in frame.to_dict(orient="records"):
        price = float(record.get("price") or 0.0)
        if not np.isfinite(price) or price <= 0:
            continue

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


def rank_top_mutual_funds(schemes: pd.DataFrame, nav_fetcher) -> pd.DataFrame:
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

        # Risk-adjusted multi-factor score (0..95)
        score = 35.0
        reasons: list[str] = []
        if ret_1y is not None:
            score += max(-15.0, min(20.0, ret_1y * 0.7))
            reasons.append(f"1Y {ret_1y:+.1f}%")
        if cagr_3y is not None:
            score += max(-10.0, min(20.0, cagr_3y * 0.85))
            reasons.append(f"3Y CAGR {cagr_3y:+.1f}%")
        if ret_6m is not None and ret_6m > 0:
            score += min(10.0, ret_6m * 0.45)
        if vol_pct < 18:
            score += 8
            reasons.append(f"Controlled vol ({vol_pct:.1f}%)")
        elif vol_pct > 25:
            score -= 5
        if drawdown > -12:
            score += 5
            reasons.append(f"1Y max DD {drawdown:.1f}%")
        confidence_pct = round(max(15.0, min(95.0, score)), 1)

        # Conservative blended annual projection capped for sanity
        hist_annual = (
            (cagr_3y * 0.6 + (ret_1y if ret_1y is not None else cagr_3y) * 0.4)
            if cagr_3y is not None
            else (ret_1y if ret_1y is not None else 10.0)
        )
        est_1y_pct = round(max(6.0, min(24.0, hist_annual * 0.75)), 2)
        target_1y_nav = round(latest_nav * (1.0 + est_1y_pct / 100.0), 2)
        review_nav = round(latest_nav * (1.0 - max(8.0, min(18.0, abs(drawdown) * 0.8)) / 100.0), 2)
        hold_horizon = (
            "5+ years (SIP)" if category in {"Small Cap", "Mid Cap"}
            else "3–5 years (SIP)" if category in {"Flexi Cap", "Large & Mid Cap", "Contra"}
            else "3+ years"
        )

        rows.append({
            "Scheme": official_name,
            "Code": code,
            "Category": category,
            "NAV (₹)": round(latest_nav, 2),
            "Target 1Y (₹)": target_1y_nav,
            "Review Stop (₹)": review_nav,
            "Est. 1Y %": est_1y_pct,
            "1M %": round(ret_1m, 2) if ret_1m is not None else None,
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
        ).head(10).reset_index(drop=True)
        result.insert(0, "Rank", range(1, len(result) + 1))
    return result
