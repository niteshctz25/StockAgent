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
