from __future__ import annotations

import hashlib
import io
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any

import pandas as pd


_COLUMN_ALIASES = {
    "symbol": {"symbol", "tradingsymbol", "nsecode", "scripsymbol"},
    "name": {"stockname", "companyname", "scripname", "name"},
    "isin": {"isin", "isinnumber"},
    "quantity": {"quantity", "qty", "units"},
    "average_price": {"averagebuyprice", "averageprice", "avgprice", "averagecost"},
    "invested": {"buyvalue", "investedvalue", "investmentvalue", "costvalue"},
    "current_price": {"closingprice", "currentprice", "ltp", "nav"},
    "current_value": {"closingvalue", "currentvalue", "marketvalue", "value"},
    "pnl": {"unrealisedpnl", "unrealizedpnl", "profitloss", "pnl", "returns"},
    "scheme": {"schemename", "fundname", "mutualfundname"},
}
_REQUIRED_STOCK_COLUMNS = {"quantity", "average_price"}
_REQUIRED_FUND_COLUMNS = {"scheme", "quantity", "invested", "current_value"}


def _normalized_label(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").strip().lower())


def _column_map(row: Sequence[Any]) -> dict[str, int]:
    result: dict[str, int] = {}
    for index, cell in enumerate(row):
        label = _normalized_label(cell)
        if not label:
            continue
        for field, aliases in _COLUMN_ALIASES.items():
            if label in aliases:
                result.setdefault(field, index)
                break
    return result


_MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
_MAX_XLSX_ENTRIES = 50
_MAX_XLSX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024  # 50 MB
_MAX_PARSED_ROWS = 5000


def _read_sheets(file_bytes: bytes, filename: str) -> dict[str, pd.DataFrame]:
    import zipfile

    if not isinstance(file_bytes, bytes) or not file_bytes:
        raise ValueError("The uploaded portfolio file is empty.")
    if len(file_bytes) > _MAX_UPLOAD_BYTES:
        raise ValueError("The uploaded portfolio file exceeds the 10 MB limit.")
    safe_name = str(filename or "").strip()
    suffix = safe_name.lower().rsplit(".", 1)[-1] if "." in safe_name else ""
    if suffix == "csv":
        frame = pd.read_csv(
            io.BytesIO(file_bytes), header=None, dtype=object, nrows=_MAX_PARSED_ROWS + 1
        )
        if len(frame) > _MAX_PARSED_ROWS:
            raise ValueError(f"CSV upload exceeds the maximum of {_MAX_PARSED_ROWS} rows.")
        return {safe_name: frame}
    if suffix != "xlsx":
        raise ValueError("Upload a Groww CSV or XLSX export.")
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as archive:
            infos = archive.infolist()
            if len(infos) > _MAX_XLSX_ENTRIES:
                raise ValueError("The uploaded Excel archive contains too many entries.")
            total_uncompressed = sum(info.file_size for info in infos)
            if total_uncompressed > _MAX_XLSX_UNCOMPRESSED_BYTES:
                raise ValueError("The uploaded Excel file expands beyond the safe size limit.")
    except zipfile.BadZipFile as exc:
        raise ValueError("The uploaded Excel file is corrupted or invalid.") from exc
    sheets = pd.read_excel(
        io.BytesIO(file_bytes), sheet_name=None, header=None, dtype=object, nrows=_MAX_PARSED_ROWS + 1
    )
    for sheet_name, frame in sheets.items():
        if len(frame) > _MAX_PARSED_ROWS:
            raise ValueError(f"Sheet '{sheet_name}' exceeds the maximum of {_MAX_PARSED_ROWS} rows.")
    return sheets


def _find_table(
    sheets: Mapping[str, pd.DataFrame], required: set[str], kind: str
) -> tuple[pd.DataFrame, dict[str, int], int, str]:
    for sheet_name, frame in sheets.items():
        for row_index, row in enumerate(frame.itertuples(index=False, name=None)):
            columns = _column_map(row)
            if required.issubset(columns):
                if kind == "stock" and not ({"symbol", "name"} & columns.keys()):
                    continue
                return frame, columns, row_index, sheet_name
    if kind == "stock":
        raise ValueError(
            "This file is not a supported stock holdings export. Expected Quantity, "
            "Average buy price, and a Symbol or Stock Name column."
        )
    raise ValueError(
        "This file is not a supported mutual-fund holdings export. Expected Scheme "
        "Name, Units, Invested Value, and Current Value columns."
    )


def _number(value: Any, label: str, *, optional: bool = False) -> float | None:
    if value is None or pd.isna(value):
        if optional:
            return None
        raise ValueError(f"{label} is missing from a portfolio row.")
    text = str(value).strip().replace(",", "").replace("₹", "").replace("%", "")
    if optional and text.upper() in {"", "-", "--", "N/A", "NA", "NULL", "NONE"}:
        return None
    try:
        result = float(text)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{label} must be a number in the portfolio export.") from exc
    if not pd.notna(result) or not math.isfinite(result):
        raise ValueError(f"{label} must be a finite number.")
    return result


def _source_date(sheets: Mapping[str, pd.DataFrame]) -> str | None:
    for frame in sheets.values():
        for row in frame.itertuples(index=False, name=None):
            for value in row:
                if not isinstance(value, str) or "as on" not in value.lower():
                    continue
                match = re.search(r"(\d{4}-\d{2}-\d{2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})", value)
                if not match:
                    continue
                date_text = match.group(1)
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_text):
                    parsed = pd.to_datetime(
                        date_text, format="%Y-%m-%d", errors="coerce"
                    )
                else:
                    parsed = pd.to_datetime(
                        date_text, dayfirst=True, errors="coerce"
                    )
                if not pd.isna(parsed):
                    return parsed.date().isoformat()
    return None


def _row_value(row: Sequence[Any], columns: Mapping[str, int], field: str) -> Any:
    index = columns.get(field)
    return row[index] if index is not None and index < len(row) else None


_SUMMARY_LABELS = {
    "total", "grandtotal", "subtotal", "portfoliototal", "nettotal", "summary",
}


def _is_summary_row(label: str) -> bool:
    normalized = _normalized_label(label)
    return not normalized or normalized in _SUMMARY_LABELS


def _company_name_key(value: Any) -> str:
    text = re.sub(r"[^a-z0-9\s]", " ", str(value or "").lower())
    tokens = [token for token in text.split() if token not in {"limited", "ltd", "pvt", "private"}]
    return "".join(tokens)


def _parse_stock_sheets(
    sheets: Mapping[str, pd.DataFrame],
    file_bytes: bytes,
    security_master: pd.DataFrame | None = None,
) -> dict[str, Any]:
    frame, columns, header_index, _ = _find_table(
        sheets, _REQUIRED_STOCK_COLUMNS, "stock"
    )
    master = security_master if security_master is not None else pd.DataFrame()
    isin_to_symbol = {
        str(row.isin).strip().upper(): str(row.symbol).strip().upper()
        for row in master.itertuples(index=False)
        if getattr(row, "isin", None) and getattr(row, "symbol", None)
    } if {"isin", "symbol"}.issubset(master.columns) else {}
    symbol_set = set(master["symbol"].astype(str).str.strip().str.upper()) if "symbol" in master else set()
    name_to_symbol = {
        _normalized_label(row.name): str(row.symbol).strip().upper()
        for row in master.itertuples(index=False)
        if getattr(row, "name", None) and getattr(row, "symbol", None)
    } if {"name", "symbol"}.issubset(master.columns) else {}
    short_name_to_symbol: dict[str, str] = {}
    if {"name", "symbol"}.issubset(master.columns):
        counts: dict[str, int] = {}
        candidates: dict[str, str] = {}
        for row in master.itertuples(index=False):
            key = _company_name_key(getattr(row, "name", ""))
            sym = str(getattr(row, "symbol", "")).strip().upper()
            if key and sym:
                counts[key] = counts.get(key, 0) + 1
                candidates[key] = sym
        short_name_to_symbol = {k: v for k, v in candidates.items() if counts[k] == 1}

    holdings: list[dict[str, Any]] = []
    for row in frame.iloc[header_index + 1:].itertuples(index=False, name=None):
        name_value = _row_value(row, columns, "name")
        symbol_value = _row_value(row, columns, "symbol")
        isin = str(_row_value(row, columns, "isin") or "").strip().upper()
        name = str(name_value or symbol_value or "").strip()
        if _is_summary_row(name):
            continue
        quantity = _number(_row_value(row, columns, "quantity"), "Quantity", optional=True)
        if quantity is None:
            continue
        if quantity <= 0:
            raise ValueError("Stock holding quantities must be greater than zero.")
        average_price = _number(_row_value(row, columns, "average_price"), "Average buy price")
        invested = _number(_row_value(row, columns, "invested"), "Buy value", optional=True)
        if invested is None:
            invested = quantity * average_price
        current_price = _number(_row_value(row, columns, "current_price"), "Closing price", optional=True)
        current_value = _number(_row_value(row, columns, "current_value"), "Closing value", optional=True)
        if current_value is None and current_price is not None:
            current_value = quantity * current_price
        if current_price is None and current_value is not None:
            current_price = current_value / quantity
        if current_value is None:
            raise ValueError("Stock export must include Closing value or Closing price.")

        # Prefer authoritative ISIN over name/symbol heuristics so holdings like
        # "Reliance Power" or "Indian Oil Corp" never map to unrelated stocks.
        raw_symbol = str(symbol_value or "").strip().upper()
        symbol = isin_to_symbol.get(isin, "") if isin else ""
        if not symbol and raw_symbol and (
            raw_symbol in symbol_set
            or (not symbol_set and re.fullmatch(r"[A-Z0-9._-]{1,40}", raw_symbol))
        ):
            symbol = raw_symbol
        if not symbol and name and name_to_symbol:
            symbol = name_to_symbol.get(_normalized_label(name), "")
            if not symbol:
                symbol = short_name_to_symbol.get(_company_name_key(name), "")

        holdings.append({
            "symbol": symbol or None,
            "name": name[:300],
            "asset_type": "STOCK",
            "isin": isin[:20] or None,
            "quantity": quantity,
            "avg_price": average_price,
            "invested": invested,
            "current_price": current_price,
            "current_value": current_value,
            "pnl": current_value - invested,
            "quote_status": "statement",
        })
    if not holdings:
        raise ValueError("No stock holdings with valid quantities were found.")
    return {
        "asset_type": "STOCK",
        "holdings": holdings,
        "source_as_of": _source_date(sheets),
        "source_hash": hashlib.sha256(file_bytes).hexdigest(),
    }


def parse_stock_holdings(
    file_bytes: bytes, filename: str, security_master: pd.DataFrame | None = None
) -> dict[str, Any]:
    sheets = _read_sheets(file_bytes, filename)
    return _parse_stock_sheets(sheets, file_bytes, security_master)


def _parse_fund_sheets(
    sheets: Mapping[str, pd.DataFrame], file_bytes: bytes
) -> dict[str, Any]:
    frame, columns, header_index, _ = _find_table(
        sheets, _REQUIRED_FUND_COLUMNS, "fund"
    )
    holdings: list[dict[str, Any]] = []
    for row in frame.iloc[header_index + 1:].itertuples(index=False, name=None):
        name = str(_row_value(row, columns, "scheme") or "").strip()
        if _is_summary_row(name):
            continue
        units = _number(_row_value(row, columns, "quantity"), "Fund units", optional=True)
        if units is None:
            continue
        if units <= 0:
            raise ValueError("Mutual-fund units must be greater than zero.")
        invested = _number(_row_value(row, columns, "invested"), "Invested value")
        current_value = _number(_row_value(row, columns, "current_value"), "Current value")
        if invested < 0 or current_value < 0:
            raise ValueError("Mutual-fund values cannot be negative.")
        holdings.append({
            "symbol": None,
            "name": name[:300],
            "asset_type": "MUTUAL_FUND",
            "isin": None,
            "quantity": units,
            "avg_price": invested / units,
            "invested": invested,
            "current_price": current_value / units,
            "current_value": current_value,
            "pnl": current_value - invested,
            "quote_status": "statement",
        })
    if not holdings:
        raise ValueError("No mutual-fund holdings with valid units were found.")
    return {
        "asset_type": "MUTUAL_FUND",
        "holdings": holdings,
        "source_as_of": _source_date(sheets),
        "source_hash": hashlib.sha256(file_bytes).hexdigest(),
    }


def parse_mutual_fund_holdings(file_bytes: bytes, filename: str) -> dict[str, Any]:
    sheets = _read_sheets(file_bytes, filename)
    return _parse_fund_sheets(sheets, file_bytes)


def parse_groww_export(
    file_bytes: bytes, filename: str, security_master: pd.DataFrame | None = None
) -> dict[str, Any]:
    sheets = _read_sheets(file_bytes, filename)
    try:
        _find_table(sheets, _REQUIRED_FUND_COLUMNS, "fund")
    except ValueError:
        return _parse_stock_sheets(sheets, file_bytes, security_master)
    return _parse_fund_sheets(sheets, file_bytes)


def refresh_holding_prices(
    holdings: Sequence[Mapping[str, Any]],
    stock_prices: Mapping[str, float],
    fund_navs: Mapping[str, float],
) -> list[dict[str, Any]]:
    refreshed: list[dict[str, Any]] = []
    for original in holdings:
        holding = dict(original)
        if holding.get("asset_type") == "MUTUAL_FUND":
            price = fund_navs.get(str(holding.get("name", "")))
        else:
            symbol = holding.get("symbol")
            price = stock_prices.get(str(symbol)) if symbol else None
        if price is not None and pd.notna(price) and math.isfinite(float(price)) and float(price) > 0:
            holding["current_price"] = float(price)
            holding["current_value"] = float(holding["quantity"]) * float(price)
            holding["quote_status"] = "refreshed"
        else:
            holding["quote_status"] = "stale"
        holding["pnl"] = float(holding["current_value"]) - float(holding["invested"])
        refreshed.append(holding)
    return refreshed


def portfolio_totals(holdings: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    invested = sum(float(item["invested"]) for item in holdings)
    current = sum(float(item["current_value"]) for item in holdings)
    pnl = current - invested
    return {
        "invested": invested,
        "current_value": current,
        "pnl": pnl,
        "pnl_pct": pnl / invested * 100 if invested else 0.0,
    }


def ai_market_instrument(
    *, symbol: str, name: str, asset_type: str, current_price: float,
    indicators: Mapping[str, Any], intraday: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    allowed = {
        "price", "today_pct", "month_pct", "six_month_pct", "rsi",
        "volatility_pct", "score", "atr", "ma20", "ma50", "ma200",
        "macd", "macd_signal", "bollinger_width", "volume_ratio",
        "avg_daily_value_20d", "return_1m_pct", "return_2m_pct",
        "return_3m_pct", "return_6m_pct", "return_1y_pct",
        "vwap", "opening_high", "opening_low", "intraday_volume_ratio",
    }
    clean_indicators = {
        key: float(value)
        for key, value in indicators.items()
        if key in allowed and isinstance(value, (int, float)) and pd.notna(value)
    }
    if intraday:
        for source, target in (
            ("vwap", "vwap"),
            ("opening_high", "opening_high"),
            ("opening_low", "opening_low"),
            ("volume_ratio", "intraday_volume_ratio"),
        ):
            value = intraday.get(source)
            if isinstance(value, (int, float)) and pd.notna(value):
                clean_indicators[target] = float(value)
    clean_indicators["price"] = float(current_price)
    return {
        "symbol": str(symbol)[:40],
        "name": str(name)[:300],
        "asset_type": asset_type,
        "indicators": clean_indicators,
    }


def validate_recommendations(
    response: Any, expected_symbols: set[str]
) -> list[dict[str, Any]]:
    if not isinstance(response, dict) or not isinstance(response.get("recommendations"), list):
        raise ValueError("AI response did not contain a recommendations list.")
    recommendations: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in response["recommendations"]:
        if not isinstance(item, dict):
            raise ValueError("AI returned an invalid recommendation record.")
        symbol = str(item.get("symbol", "")).strip().upper()
        if symbol not in expected_symbols or symbol in seen:
            raise ValueError("AI returned an unknown or duplicate instrument.")
        seen.add(symbol)
        recommendation = str(item.get("recommendation", "")).upper()
        if recommendation not in {"STRONG_BUY", "BUY", "HOLD", "TRIM", "SELL"}:
            raise ValueError("AI returned an invalid recommendation label.")
        confidence = _number(item.get("confidence_score"), "AI confidence score")
        if not 0 <= confidence <= 100:
            raise ValueError("AI confidence score must be between 0 and 100.")
        clean: dict[str, Any] = {
            "symbol": symbol,
            "recommendation": recommendation,
            "confidence_score": confidence,
            "rationale": str(item.get("rationale", "")).strip()[:10000],
            "intraday_action": str(item.get("intraday_action", "NO_SIGNAL")).upper(),
        }
        for horizon in ("1m", "2m", "3m", "6m", "1y"):
            target = _number(item.get(f"target_{horizon}"), f"{horizon} target", optional=True)
            if target is not None and target <= 0:
                raise ValueError("AI target prices must be greater than zero.")
            clean[f"target_{horizon}"] = target
        for field in ("entry_price", "stop_loss"):
            value = _number(item.get(field), field, optional=True)
            if value is not None and value <= 0:
                raise ValueError(f"{field} must be greater than zero.")
            clean[field] = value
        if clean["intraday_action"] not in {
            "BUY_SETUP", "WAIT", "NO_SIGNAL", "AVOID"
        }:
            raise ValueError("AI returned an invalid intraday action.")
        recommendations.append(clean)
    if seen != expected_symbols:
        raise ValueError("AI did not return one recommendation for each requested instrument.")
    return recommendations
