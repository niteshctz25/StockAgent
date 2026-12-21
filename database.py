import atexit
import math
import os
import re
import threading
import uuid
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable, Iterator

import bcrypt
import psycopg
from psycopg_pool import ConnectionPool
from dotenv import load_dotenv

load_dotenv()

_connection_pool: ConnectionPool | None = None
_connection_pool_url: str | None = None
_connection_pool_lock = threading.Lock()


def database_url() -> str:
    return os.getenv("DATABASE_URL", os.getenv("POSTGRES_URL", "")).strip()


def _validated_user_id(user_id: str | None) -> str:
    try:
        return str(uuid.UUID(str(user_id)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("A valid authenticated user id is required") from exc


def _validated_symbol(symbol: str) -> str:
    normalized = str(symbol or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9._-]{1,40}", normalized):
        raise ValueError("Enter a valid market symbol.")
    return normalized


def _validated_number(value: Any, label: str, minimum: float | None = None,
                      exclusive_minimum: bool = False,
                      maximum: float | None = None) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a valid number.")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{label} must be a valid number.") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} must be a finite number.")
    if minimum is not None and (
        number <= minimum if exclusive_minimum else number < minimum
    ):
        comparison = "greater than" if exclusive_minimum else "at least"
        raise ValueError(f"{label} must be {comparison} {minimum:g}.")
    if maximum is not None and number > maximum:
        raise ValueError(f"{label} must be no more than {maximum:g}.")
    return number


def _validated_trade_date(value: date | datetime | str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Enter a valid transaction date.") from exc


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, Decimal):
        return float(value) if value.is_finite() else None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if value.__class__.__name__ in {"NAType", "NaTType"}:
        return None
    item = getattr(value, "item", None)
    if callable(item):
        return _json_safe(item())
    raise TypeError(f"Unsupported portfolio snapshot value: {type(value).__name__}")


def _close_connection_pool() -> None:
    global _connection_pool, _connection_pool_url
    with _connection_pool_lock:
        if _connection_pool is not None:
            _connection_pool.close()
            _connection_pool = None
            _connection_pool_url = None


atexit.register(_close_connection_pool)


def _get_connection_pool() -> ConnectionPool:
    global _connection_pool, _connection_pool_url
    url = database_url()
    if not url:
        raise RuntimeError("DATABASE_URL is not configured")
    with _connection_pool_lock:
        if _connection_pool is not None and _connection_pool_url != url:
            _connection_pool.close()
            _connection_pool = None
        if _connection_pool is None:
            _connection_pool = ConnectionPool(
                conninfo=url,
                min_size=1,
                max_size=5,
                timeout=10,
                kwargs={"autocommit": True},
                open=False,
            )
            _connection_pool.open(wait=False)
            _connection_pool_url = url
        return _connection_pool


@contextmanager
def connect(autocommit: bool = True) -> Iterator[Any]:
    with _get_connection_pool().connection() as conn:
        if autocommit:
            yield conn
        else:
            with conn.transaction():
                yield conn


def _apply_one_time_migrations(conn) -> None:
    migration_key = "clear_virtual_history_2026_12_21"
    already_applied = conn.execute(
        "SELECT 1 FROM app_migrations WHERE migration_key = %s",
        (migration_key,),
    ).fetchone()
    if already_applied:
        return
    # Only clear paper-trading history; never touch real holdings, market data, or analysis.
    conn.execute("DELETE FROM virtual_transactions")
    conn.execute("DELETE FROM virtual_positions")
    conn.execute(
        "INSERT INTO app_migrations (migration_key) VALUES (%s) ON CONFLICT DO NOTHING",
        (migration_key,),
    )


def init_database() -> None:
    if not database_url():
        return
    schema = (Path(__file__).with_name("schema.sql")).read_text(encoding="utf-8")
    with connect() as conn:
        conn.execute(schema)
    with connect(autocommit=False) as conn:
        _apply_one_time_migrations(conn)
    default_username = os.getenv("APP_USERNAME", "").strip()
    default_password = os.getenv("APP_PASSWORD", "")
    if default_username and default_password:
        get_or_create_user(default_username, full_name="Nitesh Singh", app_password=default_password)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def get_or_create_user(username: str, full_name: str = "", email: str = "", app_password: str = "") -> str:
    if not database_url():
        raise RuntimeError("DATABASE_URL is not configured")
    username = username.strip().lower()
    if not username or not app_password:
        raise ValueError("A username and password are required")
    with connect() as conn:
        row = conn.execute(
            "SELECT user_id::text FROM users WHERE lower(username) = %s", (username,)
        ).fetchone()
        if row:
            return row[0]
        password_hash = hash_password(app_password)
        row = conn.execute(
            """
            INSERT INTO users (username, full_name, email, password_hash)
            VALUES (%s, %s, %s, %s)
            RETURNING user_id::text
            """,
            (username, full_name or username, email or None, password_hash),
        ).fetchone()
        return row[0]


def authenticate_user(username: str, password: str) -> str | None:
    if not database_url() or not username.strip() or not password:
        return None
    with connect() as conn:
        row = conn.execute(
            "SELECT user_id::text, password_hash FROM users WHERE lower(username) = %s",
            (username.strip().lower(),),
        ).fetchone()
    if not row:
        return None
    user_id, password_hash = row
    return user_id if verify_password(password, password_hash) else None


def register_user(username: str, full_name: str, password: str) -> str:
    if not database_url():
        raise RuntimeError("DATABASE_URL is not configured")

    username = username.strip().lower()
    full_name = full_name.strip()
    if not re.fullmatch(r"[a-z0-9._-]{3,32}", username):
        raise ValueError("Username must be 3–32 characters using letters, numbers, dot, underscore, or hyphen.")
    if not full_name or len(full_name) > 150:
        raise ValueError("Enter a full name of no more than 150 characters.")
    if len(password) < 12:
        raise ValueError("Password must contain at least 12 characters.")
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password must be no more than 72 bytes.")

    password_hash = hash_password(password)
    try:
        with connect(autocommit=False) as conn:
            exists = conn.execute(
                "SELECT 1 FROM users WHERE lower(username) = %s",
                (username,),
            ).fetchone()
            if exists:
                raise ValueError("That username is already registered.")
            row = conn.execute(
                """
                INSERT INTO users (username, full_name, password_hash)
                VALUES (%s, %s, %s)
                RETURNING user_id::text
                """,
                (username, full_name, password_hash),
            ).fetchone()
            return row[0]
    except psycopg.errors.UniqueViolation as exc:
        raise ValueError("That username is already registered.") from exc


def get_user_profile(user_id: str) -> dict[str, str] | None:
    user_id = _validated_user_id(user_id)
    with connect() as conn:
        row = conn.execute(
            """
            SELECT username, full_name, risk_profile
            FROM users
            WHERE user_id = %s::uuid
            """,
            (user_id,),
        ).fetchone()
    if not row:
        return None
    return {
        "username": row[0],
        "full_name": row[1] or row[0],
        "risk_profile": row[2],
    }


def update_user_profile(user_id: str, full_name: str, risk_profile: str) -> dict[str, str]:
    user_id = _validated_user_id(user_id)
    clean_name = str(full_name or "").strip()
    if not clean_name or len(clean_name) > 150:
        raise ValueError("Enter a full name of no more than 150 characters.")
    clean_risk = str(risk_profile or "").strip().upper()
    if clean_risk not in ("CONSERVATIVE", "MODERATE", "AGGRESSIVE"):
        raise ValueError("Select a valid risk profile.")
    with connect() as conn:
        row = conn.execute(
            """
            UPDATE users
            SET full_name = %s, risk_profile = %s
            WHERE user_id = %s::uuid
            RETURNING username, full_name, risk_profile
            """,
            (clean_name, clean_risk, user_id),
        ).fetchone()
    if not row:
        raise LookupError("Account profile not found.")
    return {
        "username": row[0],
        "full_name": row[1] or row[0],
        "risk_profile": row[2],
    }


def touch_login(user_id: str) -> None:
    user_id = _validated_user_id(user_id)
    with connect() as conn:
        conn.execute(
            "UPDATE users SET last_login_at = now() WHERE user_id = %s::uuid",
            (user_id,),
        )


def start_refresh_run(user_id: str | None, run_type: str) -> str:
    user_id = _validated_user_id(user_id) if user_id is not None else None
    if run_type not in ("MORNING", "MANUAL", "INTRADAY"):
        raise ValueError("Invalid refresh run type.")
    with connect() as conn:
        row = conn.execute(
            """
            INSERT INTO refresh_runs (user_id, run_type, status)
            VALUES (%s::uuid, %s, 'RUNNING')
            RETURNING id::text
            """,
            (user_id, run_type),
        ).fetchone()
        return row[0]


def finish_refresh_run(user_id: str | None, run_id: str, status: str,
                       records_updated: int = 0, error_message: str = "") -> None:
    user_id = _validated_user_id(user_id) if user_id is not None else None
    try:
        run_id = str(uuid.UUID(str(run_id)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("A valid refresh run id is required.") from exc
    if status not in ("SUCCESS", "PARTIAL", "FAILED"):
        raise ValueError("Invalid refresh run status.")
    if isinstance(records_updated, bool) or not isinstance(records_updated, int) or records_updated < 0:
        raise ValueError("Updated record count must be a non-negative integer.")
    with connect() as conn:
        result = conn.execute(
            """
            UPDATE refresh_runs
            SET status = %s, records_updated = %s, error_message = %s,
                completed_at = now()
            WHERE id = %s::uuid AND user_id IS NOT DISTINCT FROM %s::uuid
            """,
            (status, records_updated, error_message or None, run_id, user_id),
        )
        if result.rowcount != 1:
            raise LookupError("Refresh run not found for this user.")


def save_portfolio_snapshot(user_id: str, source: str, holdings: Iterable[dict], invested: float,
                            current: float, pnl: float, pnl_pct: float) -> str:
    import json
    user_id = _validated_user_id(user_id)
    source = str(source or "").strip()
    if not source or len(source) > 30:
        raise ValueError("Snapshot source must be 1–30 characters.")
    holdings_json = json.dumps(
        _json_safe(list(holdings)), separators=(",", ":"), allow_nan=False
    )
    invested = _validated_number(
        invested, "Invested value", minimum=0, maximum=999_999_999_999.99
    )
    current = _validated_number(
        current, "Current value", minimum=0, maximum=999_999_999_999.99
    )
    pnl = _validated_number(pnl, "Profit and loss", maximum=999_999_999_999.99)
    if abs(pnl) > 999_999_999_999.99:
        raise ValueError("Profit and loss exceeds the supported amount.")
    pnl_pct = _validated_number(
        pnl_pct, "Profit and loss percentage", maximum=99_999.99
    )
    if abs(pnl_pct) > 99_999.99:
        raise ValueError("Profit and loss percentage exceeds the supported amount.")
    with connect(autocommit=False) as conn:
        existing = conn.execute(
            """
            SELECT id::text
            FROM portfolio_snapshots
            WHERE user_id = %s::uuid AND source = %s AND holdings = %s::jsonb
              AND invested_value = %s AND current_value = %s
              AND total_pnl = %s AND pnl_pct = %s
            ORDER BY captured_at DESC
            LIMIT 1
            """,
            (user_id, source, holdings_json, invested, current, pnl, pnl_pct),
        ).fetchone()
        if existing:
            return existing[0]
        row = conn.execute(
            """
            INSERT INTO portfolio_snapshots
                (user_id, source, holdings, invested_value, current_value, total_pnl, pnl_pct)
            VALUES (%s::uuid, %s, %s::jsonb, %s, %s, %s, %s)
            RETURNING id::text
            """,
            (user_id, source, holdings_json, invested, current, pnl, pnl_pct),
        ).fetchone()
        return row[0]


def _validated_portfolio_import(holdings: Iterable[dict]) -> list[dict[str, Any]]:
    import json

    items = list(holdings)
    if not items or len(items) > 2000:
        raise ValueError("A portfolio import must contain 1–2,000 holdings.")
    clean_items: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Portfolio import rows must be objects.")
        name = str(item.get("name", "")).strip()
        if not name or len(name) > 300:
            raise ValueError("Every imported holding must have a valid name.")
        asset_type = item.get("asset_type")
        if asset_type not in ("STOCK", "MUTUAL_FUND"):
            raise ValueError("Invalid imported asset type.")
        symbol = str(item.get("symbol") or "").strip().upper() or None
        if symbol is not None:
            symbol = _validated_symbol(symbol)
        isin = str(item.get("isin") or "").strip().upper() or None
        if isin is not None and not re.fullmatch(r"[A-Z0-9]{6,20}", isin):
            raise ValueError("Imported ISIN is invalid.")
        quantity = _validated_number(
            item.get("quantity"), "Quantity", minimum=0, exclusive_minimum=True,
            maximum=99_999_999.9999,
        )
        avg_price = _validated_number(
            item.get("avg_price"), "Average price", minimum=0,
            maximum=9_999_999_999.99,
        )
        invested = _validated_number(
            item.get("invested"), "Invested value", minimum=0,
            maximum=999_999_999_999.99,
        )
        current_price = item.get("current_price")
        if current_price is not None:
            current_price = _validated_number(
                current_price, "Current price", minimum=0,
                maximum=9_999_999_999.99,
            )
        current_value = _validated_number(
            item.get("current_value"), "Current value", minimum=0,
            maximum=999_999_999_999.99,
        )
        quote_status = item.get("quote_status", "statement")
        if quote_status not in ("statement", "refreshed", "stale"):
            raise ValueError("Invalid portfolio quote status.")
        clean_items.append({
            "symbol": symbol,
            "name": name,
            "asset_type": asset_type,
            "isin": isin,
            "quantity": quantity,
            "avg_price": avg_price,
            "invested": invested,
            "current_price": current_price,
            "current_value": current_value,
            "pnl": current_value - invested,
            "quote_status": quote_status,
        })
    json.dumps(clean_items, separators=(",", ":"), allow_nan=False)
    return clean_items


def save_user_portfolio_import(
    user_id: str, asset_type: str, holdings: Iterable[dict],
    source_hash: str, source_as_of: date | str | None = None,
) -> bool:
    import json

    user_id = _validated_user_id(user_id)
    if asset_type not in ("STOCK", "MUTUAL_FUND"):
        raise ValueError("Invalid portfolio import type.")
    source_hash = str(source_hash or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", source_hash):
        raise ValueError("A valid portfolio file fingerprint is required.")
    clean_items = _validated_portfolio_import(holdings)
    if any(item["asset_type"] != asset_type for item in clean_items):
        raise ValueError("Portfolio import rows do not match the selected asset type.")
    if isinstance(source_as_of, str):
        try:
            source_as_of = date.fromisoformat(source_as_of)
        except ValueError as exc:
            raise ValueError("The source portfolio date must be an ISO date.") from exc
    with connect(autocommit=False) as conn:
        result = conn.execute(
            """
            INSERT INTO portfolio_imports
                (user_id, asset_type, holdings, source_hash, source_as_of)
            VALUES (%s::uuid, %s, %s::jsonb, %s, %s)
            ON CONFLICT (user_id, asset_type) DO UPDATE
            SET holdings = EXCLUDED.holdings,
                source_hash = EXCLUDED.source_hash,
                source_as_of = EXCLUDED.source_as_of,
                uploaded_at = now(),
                refreshed_at = NULL
            WHERE portfolio_imports.source_hash IS DISTINCT FROM EXCLUDED.source_hash
               OR portfolio_imports.refreshed_at IS NOT NULL
            RETURNING source_hash
            """,
            (user_id, asset_type, json.dumps(clean_items, separators=(",", ":"), allow_nan=False),
             source_hash, source_as_of),
        ).fetchone()
        return result is not None


def get_user_portfolio_imports(user_id: str) -> dict[str, dict[str, Any]]:
    user_id = _validated_user_id(user_id)
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT asset_type, holdings, source_as_of, uploaded_at, refreshed_at
            FROM portfolio_imports
            WHERE user_id = %s::uuid
            ORDER BY asset_type
            """,
            (user_id,),
        ).fetchall()
    return {
        row[0]: {
            "holdings": row[1] or [],
            "source_as_of": row[2],
            "uploaded_at": row[3],
            "refreshed_at": row[4],
        }
        for row in rows
    }


def update_user_portfolio_import(
    user_id: str, asset_type: str, holdings: Iterable[dict]
) -> None:
    user_id = _validated_user_id(user_id)
    if asset_type not in ("STOCK", "MUTUAL_FUND"):
        raise ValueError("Invalid portfolio import type.")
    clean_items = _validated_portfolio_import(holdings)
    if any(item["asset_type"] != asset_type for item in clean_items):
        raise ValueError("Portfolio rows do not match the selected asset type.")
    import json

    with connect() as conn:
        result = conn.execute(
            """
            UPDATE portfolio_imports
            SET holdings = %s::jsonb, refreshed_at = now()
            WHERE user_id = %s::uuid AND asset_type = %s
            """,
            (json.dumps(clean_items, separators=(",", ":"), allow_nan=False), user_id, asset_type),
        )
        if result.rowcount != 1:
            raise LookupError("Portfolio import not found for this user.")


def get_user_id_by_username(username: str) -> str | None:
    normalized = str(username or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,32}", normalized):
        raise ValueError("A valid StockAgent username is required.")
    with connect() as conn:
        row = conn.execute(
            "SELECT user_id::text FROM users WHERE LOWER(username) = %s",
            (normalized,),
        ).fetchone()
    return row[0] if row else None


def save_portfolio_ai_report(
    user_id: str, context_snapshot_id: str, run_type: str, market_summary: str,
    recommendations: Iterable[dict[str, Any]],
) -> str:
    import json

    user_id = _validated_user_id(user_id)
    if run_type not in ("MORNING", "INTRADAY"):
        raise ValueError("Invalid AI report type.")
    market_summary = str(market_summary or "").strip()
    if len(market_summary) > 10000:
        raise ValueError("AI report summary is too long.")
    records = list(recommendations)
    if not records or len(records) > 100:
        raise ValueError("AI report must contain 1–100 recommendations.")
    snapshot_id = str(uuid.UUID(str(context_snapshot_id)))
    validated: list[dict[str, Any]] = []
    for item in records:
        symbol = _validated_symbol(item.get("symbol"))
        asset_type = item.get("asset_type")
        if asset_type not in ("STOCK", "ETF", "MUTUAL_FUND"):
            raise ValueError("Invalid AI report asset type.")
        recommendation = item.get("recommendation")
        if recommendation not in ("STRONG_BUY", "BUY", "HOLD", "TRIM", "SELL"):
            raise ValueError("Invalid AI recommendation.")
        current_price = _validated_number(
            item.get("current_price"), "Current price", minimum=0,
            maximum=9_999_999_999.99,
        )
        targets = [
            _validated_number(item.get(f"target_{horizon}"), f"{horizon} target",
                              minimum=0, maximum=9_999_999_999.99)
            if item.get(f"target_{horizon}") is not None else None
            for horizon in ("1m", "2m", "3m", "6m", "1y")
        ]
        confidence = _validated_number(
            item.get("confidence_score"), "Confidence score", minimum=0, maximum=100
        )
        rationale = str(item.get("rationale", "")).strip()
        if len(rationale) > 10000:
            raise ValueError("AI recommendation rationale is too long.")
        entry = {
            "symbol": symbol,
            "name": str(item.get("name", ""))[:300],
            "asset_type": asset_type,
            "held": bool(item.get("held", False)),
            "current_price": current_price,
            "recommendation": recommendation,
            "confidence_score": confidence,
            "rationale": rationale,
            "intraday_action": str(item.get("intraday_action", "NO_SIGNAL"))[:20],
            "entry_price": (
                _validated_number(item["entry_price"], "Entry price", minimum=0,
                                  maximum=9_999_999_999.99)
                if item.get("entry_price") is not None else None
            ),
            "stop_loss": (
                _validated_number(item["stop_loss"], "Stop loss", minimum=0,
                                  maximum=9_999_999_999.99)
                if item.get("stop_loss") is not None else None
            ),
        }
        for horizon, target in zip(("1m", "2m", "3m", "6m", "1y"), targets):
            entry[f"target_{horizon}"] = target
        validated.append(entry)

    json.dumps(validated, separators=(",", ":"), allow_nan=False)
    with connect(autocommit=False) as conn:
        if not conn.execute(
            """
            SELECT 1 FROM portfolio_snapshots
            WHERE id = %s::uuid AND user_id = %s::uuid
            """,
            (snapshot_id, user_id),
        ).fetchone():
            raise ValueError("The linked portfolio snapshot does not belong to this user.")
        report_row = conn.execute(
            """
            INSERT INTO portfolio_ai_reports
                (user_id, context_snapshot_id, run_type, market_summary, recommendations)
            VALUES (%s::uuid, %s::uuid, %s, %s, %s::jsonb)
            RETURNING id::text
            """,
            (user_id, snapshot_id, run_type, market_summary,
             json.dumps(validated, separators=(",", ":"), allow_nan=False)),
        ).fetchone()
        for item in validated:
            conn.execute(
                """
                INSERT INTO analysis_history
                    (user_id, symbol, asset_type, current_price, target_1m, target_2m,
                     target_3m, target_6m, target_1y, recommendation,
                     confidence_score, rationale, context_snapshot_id)
                VALUES (%s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::uuid)
                """,
                (user_id, item["symbol"], item["asset_type"], item["current_price"],
                 item["target_1m"], item["target_2m"], item["target_3m"],
                 item["target_6m"], item["target_1y"], item["recommendation"],
                 item["confidence_score"],
                 item["rationale"], snapshot_id),
            )
        return report_row[0]


def get_latest_portfolio_ai_report(
    user_id: str, run_type: str | None = None
) -> dict[str, Any] | None:
    user_id = _validated_user_id(user_id)
    if run_type not in (None, "MORNING", "INTRADAY"):
        raise ValueError("Invalid AI report type.")
    with connect() as conn:
        row = conn.execute(
            """
            SELECT run_type, market_summary, recommendations, generated_at
            FROM portfolio_ai_reports
            WHERE user_id = %s::uuid AND (%s IS NULL OR run_type = %s)
            ORDER BY generated_at DESC
            LIMIT 1
            """,
            (user_id, run_type, run_type),
        ).fetchone()
    if not row:
        return None
    return {
        "run_type": row[0],
        "market_summary": row[1],
        "recommendations": row[2] or [],
        "generated_at": row[3],
    }


def _insert_user_action(conn, user_id: str, symbol: str, asset_type: str,
                        action_type: str, quantity: float | None = None,
                        execution_price: float | None = None, user_note: str = "",
                        linked_analysis_id: str | None = None) -> str:
    row = conn.execute(
        """
        INSERT INTO user_actions
            (user_id, symbol, asset_type, action_type, quantity, execution_price,
             linked_analysis_id, user_note)
        VALUES (%s::uuid, %s, %s, %s, %s, %s, %s::uuid, %s)
        RETURNING id::text
        """,
        (user_id, symbol, asset_type, action_type, quantity, execution_price,
         linked_analysis_id, user_note or None),
    ).fetchone()
    return row[0]


def add_watchlist_item(user_id: str, symbol: str, asset_name: str = "", asset_type: str = "STOCK",
                       notes: str = "", target_buy_price: float | None = None) -> bool:
    user_id = _validated_user_id(user_id)
    symbol = _validated_symbol(symbol)
    if asset_type not in ("STOCK", "ETF", "MUTUAL_FUND"):
        raise ValueError("Invalid watchlist asset type.")
    if target_buy_price is not None:
        target_buy_price = _validated_number(
            target_buy_price, "Target buy price", minimum=0, maximum=9_999_999_999.99
        )
    asset_name = str(asset_name or "").strip()
    notes = str(notes or "").strip()
    if len(asset_name) > 300 or len(notes) > 2000:
        raise ValueError("Watchlist name or notes exceed the allowed length.")
    with connect(autocommit=False) as conn:
        conn.execute(
            """
            INSERT INTO watchlists (user_id, symbol, asset_name, asset_type, notes, target_buy_price)
            VALUES (%s::uuid, %s, %s, %s, %s, %s)
            ON CONFLICT (user_id, symbol) DO UPDATE
            SET asset_name = EXCLUDED.asset_name, asset_type = EXCLUDED.asset_type,
                notes = EXCLUDED.notes, target_buy_price = EXCLUDED.target_buy_price
            """,
            (user_id, symbol.upper(), asset_name, asset_type, notes or None, target_buy_price),
        )
        _insert_user_action(
            conn, user_id, symbol, asset_type, "WATCH",
            user_note="Added or updated watchlist item",
        )
        return True


def get_watchlist(user_id: str) -> list[dict[str, Any]]:
    user_id = _validated_user_id(user_id)
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT id::text, symbol, asset_name, asset_type, notes, target_buy_price,
                   added_at
            FROM watchlists
            WHERE user_id = %s::uuid
            ORDER BY added_at DESC
            """,
            (user_id,),
        ).fetchall()
    return [
        {"id": r[0], "symbol": r[1], "asset_name": r[2], "asset_type": r[3],
         "notes": r[4], "target_buy_price": float(r[5]) if r[5] is not None else None,
         "added_at": r[6]}
        for r in rows
    ]


def remove_watchlist_item(user_id: str, symbol: str) -> None:
    user_id = _validated_user_id(user_id)
    symbol = _validated_symbol(symbol)
    with connect() as conn:
        conn.execute(
            "DELETE FROM watchlists WHERE user_id = %s::uuid AND symbol = %s",
            (user_id, symbol.upper()),
        )


def record_user_action(user_id: str, symbol: str, asset_type: str, action_type: str,
                       quantity: float | None = None, execution_price: float | None = None,
                       linked_analysis_id: str | None = None, user_note: str = "") -> str:
    user_id = _validated_user_id(user_id)
    symbol = _validated_symbol(symbol)
    if asset_type not in ("STOCK", "ETF", "MUTUAL_FUND"):
        raise ValueError("Invalid action asset type.")
    if action_type not in ("BUY", "HOLD", "SELL", "TRIM", "WATCH"):
        raise ValueError("Invalid user action.")
    if quantity is not None:
        quantity = _validated_number(
            quantity, "Quantity", minimum=0, exclusive_minimum=True,
            maximum=99_999_999.9999,
        )
    if execution_price is not None:
        execution_price = _validated_number(
            execution_price, "Execution price", minimum=0,
            maximum=9_999_999_999.99,
        )
    user_note = str(user_note or "").strip()
    if len(user_note) > 2000:
        raise ValueError("Action note must be 2,000 characters or fewer.")
    if linked_analysis_id is not None:
        try:
            linked_analysis_id = str(uuid.UUID(str(linked_analysis_id)))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("A valid analysis id is required.") from exc

    with connect(autocommit=False) as conn:
        if linked_analysis_id and not conn.execute(
            """
            SELECT 1 FROM analysis_history
            WHERE id = %s::uuid AND user_id = %s::uuid
            """,
            (linked_analysis_id, user_id),
        ).fetchone():
            raise ValueError("The linked analysis does not belong to this user.")
        return _insert_user_action(
            conn, user_id, symbol, asset_type, action_type,
            quantity, execution_price, user_note, linked_analysis_id,
        )


def save_analysis(user_id: str, context_snapshot_id: str | None, symbol: str, asset_type: str,
                  current_price: float, target_3m: float | None, target_6m: float | None,
                  target_1y: float | None, recommendation: str, confidence_score: float,
                  rationale: str = "") -> str:
    user_id = _validated_user_id(user_id)
    symbol = _validated_symbol(symbol)
    if asset_type not in ("STOCK", "ETF", "MUTUAL_FUND"):
        raise ValueError("Invalid analysis asset type.")
    if recommendation not in ("STRONG_BUY", "BUY", "HOLD", "TRIM", "SELL"):
        raise ValueError("Invalid recommendation.")
    current_price = _validated_number(
        current_price, "Current price", minimum=0, maximum=9_999_999_999.99
    )
    targets = [
        _validated_number(value, "Target price", minimum=0, maximum=9_999_999_999.99)
        if value is not None else None
        for value in (target_3m, target_6m, target_1y)
    ]
    target_3m, target_6m, target_1y = targets
    confidence_score = _validated_number(
        confidence_score, "Confidence score", minimum=0, maximum=100
    )
    rationale = str(rationale or "").strip()
    if len(rationale) > 10000:
        raise ValueError("Analysis rationale must be 10,000 characters or fewer.")
    if context_snapshot_id is not None:
        try:
            context_snapshot_id = str(uuid.UUID(str(context_snapshot_id)))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("A valid portfolio snapshot id is required.") from exc
    with connect(autocommit=False) as conn:
        if context_snapshot_id and not conn.execute(
            """
            SELECT 1 FROM portfolio_snapshots
            WHERE id = %s::uuid AND user_id = %s::uuid
            """,
            (context_snapshot_id, user_id),
        ).fetchone():
            raise ValueError("The linked portfolio snapshot does not belong to this user.")
        row = conn.execute(
            """
            INSERT INTO analysis_history
                (user_id, context_snapshot_id, symbol, asset_type, current_price,
                 target_3m, target_6m, target_1y, recommendation, confidence_score, rationale)
            VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id::text
            """,
            (user_id, context_snapshot_id, symbol.upper(), asset_type, current_price,
             target_3m, target_6m, target_1y, recommendation, confidence_score, rationale),
        ).fetchone()
        return row[0]


def build_user_ai_context(user_id: str) -> dict[str, Any]:
    user_id = _validated_user_id(user_id)
    with connect() as conn:
        latest = conn.execute(
            """
            SELECT holdings, invested_value, current_value, total_pnl, pnl_pct, captured_at
            FROM portfolio_snapshots
            WHERE user_id = %s::uuid
            ORDER BY captured_at DESC LIMIT 1
            """,
            (user_id,),
        ).fetchone()
        history = conn.execute(
            """
            SELECT invested_value, current_value, total_pnl, pnl_pct, captured_at
            FROM portfolio_snapshots
            WHERE user_id = %s::uuid
            ORDER BY captured_at DESC LIMIT 30
            """,
            (user_id,),
        ).fetchall()
        watchlist = conn.execute(
            """
            SELECT symbol, asset_name, asset_type, target_buy_price, added_at
            FROM watchlists
            WHERE user_id = %s::uuid
            ORDER BY added_at DESC
            """,
            (user_id,),
        ).fetchall()
        actions = conn.execute(
            """
            SELECT symbol, asset_type, action_type, quantity, execution_price, user_note, acted_at
            FROM user_actions
            WHERE user_id = %s::uuid
            ORDER BY acted_at DESC LIMIT 100
            """,
            (user_id,),
        ).fetchall()
        virtual_positions = conn.execute(
            """
            SELECT stock_symbol, stock_name, exchange, remaining_quantity, cost_basis
            FROM virtual_positions
            WHERE user_id = %s::uuid AND remaining_quantity > 0
            ORDER BY stock_symbol
            """,
            (user_id,),
        ).fetchall()
        virtual_transactions = conn.execute(
            """
            SELECT stock_symbol, exchange, transaction_type, transaction_date,
                   quantity, price, brokerage, other_charges, allocated_cost_basis, realized_pnl
            FROM virtual_transactions
            WHERE user_id = %s::uuid
            ORDER BY transaction_date DESC, created_at DESC
            LIMIT 200
            """,
            (user_id,),
        ).fetchall()

    return {
        "latest_portfolio": {
            "holdings": latest[0] if latest else [],
            "invested_value": float(latest[1]) if latest else 0,
            "current_value": float(latest[2]) if latest else 0,
            "total_pnl": float(latest[3]) if latest else 0,
            "pnl_pct": float(latest[4]) if latest else 0,
            "captured_at": latest[5] if latest else None,
        } if latest else None,
        "portfolio_history": [
            {"invested_value": float(r[0]), "current_value": float(r[1]),
             "total_pnl": float(r[2]), "pnl_pct": float(r[3]), "captured_at": r[4]}
            for r in history
        ],
        "watchlist": [
            {"symbol": r[0], "asset_name": r[1], "asset_type": r[2],
             "target_buy_price": float(r[3]) if r[3] is not None else None, "added_at": r[4]}
            for r in watchlist
        ],
        "actions": [
            {"symbol": r[0], "asset_type": r[1], "action_type": r[2],
             "quantity": float(r[3]) if r[3] is not None else None,
             "execution_price": float(r[4]) if r[4] is not None else None,
             "user_note": r[5], "acted_at": r[6]}
            for r in actions
        ],
        "virtual_positions": [
            {"symbol": r[0], "stock_name": r[1], "exchange": r[2],
             "remaining_quantity": float(r[3]), "cost_basis": float(r[4])}
            for r in virtual_positions
        ],
        "virtual_transactions": [
            {"symbol": r[0], "exchange": r[1], "transaction_type": r[2],
             "transaction_date": r[3], "quantity": float(r[4]), "price": float(r[5]),
             "brokerage": float(r[6]), "other_charges": float(r[7]),
             "allocated_cost_basis": float(r[8]) if r[8] is not None else None,
             "realized_pnl": float(r[9]) if r[9] is not None else None}
            for r in virtual_transactions
        ],
    }


def virtual_buy(user_id: str, stock_symbol: str, stock_name: str, exchange: str,
                transaction_date, quantity: float, price: float,
                brokerage: float = 0, other_charges: float = 0, notes: str = "") -> str:
    user_id = _validated_user_id(user_id)
    stock_symbol = _validated_symbol(stock_symbol)
    if exchange not in ("NSE", "BSE"):
        raise ValueError("Exchange must be NSE or BSE")
    transaction_date = _validated_trade_date(transaction_date)
    quantity = _validated_number(
        quantity, "Quantity", minimum=0, exclusive_minimum=True,
        maximum=99_999_999.9999,
    )
    price = _validated_number(price, "Price", minimum=0, maximum=9_999_999_999.99)
    brokerage = _validated_number(
        brokerage, "Brokerage", minimum=0, maximum=9_999_999_999.99
    )
    other_charges = _validated_number(
        other_charges, "Other charges", minimum=0, maximum=9_999_999_999.99
    )
    stock_name = str(stock_name or "").strip()
    if len(stock_name) > 300:
        raise ValueError("Stock name must be 300 characters or fewer.")
    notes = str(notes or "").strip()
    if len(notes) > 2000:
        raise ValueError("Trade notes must be 2,000 characters or fewer.")
    gross_cost = quantity * price
    total_cost = gross_cost + brokerage + other_charges
    if total_cost > 999_999_999_999.99:
        raise ValueError("Total purchase cost exceeds the supported amount.")
    with connect(autocommit=False) as conn:
        row = conn.execute(
            """
            INSERT INTO virtual_transactions
                (user_id, stock_symbol, stock_name, exchange, transaction_type,
                 transaction_date, quantity, price, brokerage, other_charges, notes)
            VALUES (%s::uuid, %s, %s, %s, 'BUY', %s, %s, %s, %s, %s, %s)
            RETURNING id::text
            """,
            (user_id, stock_symbol.upper(), stock_name, exchange, transaction_date,
             quantity, price, brokerage, other_charges, notes or None),
        ).fetchone()
        existing = conn.execute(
            """
            SELECT remaining_quantity, cost_basis
            FROM virtual_positions
            WHERE user_id = %s::uuid AND stock_symbol = %s AND exchange = %s
            FOR UPDATE
            """,
            (user_id, stock_symbol.upper(), exchange),
        ).fetchone()
        if existing:
            old_qty = float(existing[0])
            old_cost = float(existing[1])
            new_qty = old_qty + quantity
            new_cost = old_cost + total_cost
        else:
            new_qty = quantity
            new_cost = total_cost
        new_qty = _validated_number(
            new_qty, "Position quantity", minimum=0, maximum=99_999_999.9999
        )
        new_cost = _validated_number(
            new_cost, "Position cost basis", minimum=0, maximum=999_999_999_999.99
        )
        conn.execute(
            """
            INSERT INTO virtual_positions
                (user_id, stock_symbol, stock_name, exchange, remaining_quantity, cost_basis, updated_at)
            VALUES (%s::uuid, %s, %s, %s, %s, %s, now())
            ON CONFLICT (user_id, stock_symbol, exchange) DO UPDATE
            SET stock_name = EXCLUDED.stock_name,
                remaining_quantity = EXCLUDED.remaining_quantity,
                cost_basis = EXCLUDED.cost_basis,
                updated_at = now()
            """,
            (user_id, stock_symbol.upper(), stock_name, exchange, new_qty, new_cost),
        )
        _insert_user_action(
            conn, user_id, stock_symbol, "STOCK", "BUY",
            quantity, price, notes,
        )
        return row[0]


def virtual_sell(user_id: str, stock_symbol: str, exchange: str, transaction_date,
                 quantity: float, price: float, brokerage: float = 0,
                 other_charges: float = 0, notes: str = "") -> str:
    user_id = _validated_user_id(user_id)
    stock_symbol = _validated_symbol(stock_symbol)
    if exchange not in ("NSE", "BSE"):
        raise ValueError("Exchange must be NSE or BSE")
    transaction_date = _validated_trade_date(transaction_date)
    quantity = _validated_number(
        quantity, "Quantity", minimum=0, exclusive_minimum=True,
        maximum=99_999_999.9999,
    )
    price = _validated_number(price, "Price", minimum=0, maximum=9_999_999_999.99)
    brokerage = _validated_number(
        brokerage, "Brokerage", minimum=0, maximum=9_999_999_999.99
    )
    other_charges = _validated_number(
        other_charges, "Other charges", minimum=0, maximum=9_999_999_999.99
    )
    notes = str(notes or "").strip()
    if len(notes) > 2000:
        raise ValueError("Trade notes must be 2,000 characters or fewer.")
    with connect(autocommit=False) as conn:
        position = conn.execute(
            """
            SELECT stock_name, remaining_quantity, cost_basis
            FROM virtual_positions
            WHERE user_id = %s::uuid AND stock_symbol = %s AND exchange = %s
            FOR UPDATE
            """,
            (user_id, stock_symbol.upper(), exchange),
        ).fetchone()
        if not position:
            raise ValueError("No active virtual position found")
        stock_name, remaining_qty, cost_basis = position[0], float(position[1]), float(position[2])
        if quantity > remaining_qty:
            raise ValueError("Cannot sell more virtual shares than the remaining quantity")

        remaining_cost = cost_basis * (quantity / remaining_qty) if remaining_qty else 0
        remaining_qty_after = remaining_qty - quantity
        remaining_cost_after = cost_basis - remaining_cost
        sale_proceeds = quantity * price
        allocated_cost = remaining_cost
        realized_pnl = sale_proceeds - allocated_cost - brokerage - other_charges
        if sale_proceeds > 999_999_999_999.99 or abs(realized_pnl) > 999_999_999_999.99:
            raise ValueError("Sale totals exceed the supported amount.")

        row = conn.execute(
            """
            INSERT INTO virtual_transactions
                (user_id, stock_symbol, stock_name, exchange, transaction_type,
                 transaction_date, quantity, price, brokerage, other_charges, notes,
                 allocated_cost_basis, realized_pnl)
            VALUES (%s::uuid, %s, %s, %s, 'SELL', %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id::text
            """,
            (user_id, stock_symbol.upper(), stock_name, exchange, transaction_date,
             quantity, price, brokerage, other_charges, notes or None,
             allocated_cost, realized_pnl),
        ).fetchone()

        if remaining_qty_after <= 1e-9:
            conn.execute(
                "DELETE FROM virtual_positions WHERE user_id = %s::uuid AND stock_symbol = %s AND exchange = %s",
                (user_id, stock_symbol.upper(), exchange),
            )
        else:
            conn.execute(
                """
                UPDATE virtual_positions
                SET remaining_quantity = %s, cost_basis = %s, updated_at = now()
                WHERE user_id = %s::uuid AND stock_symbol = %s AND exchange = %s
                """,
                (remaining_qty_after, remaining_cost_after, user_id, stock_symbol.upper(), exchange),
            )
        _insert_user_action(
            conn, user_id, stock_symbol, "STOCK", "SELL",
            quantity, price, notes,
        )
        return row[0]


def get_virtual_transactions(user_id: str) -> list[dict[str, Any]]:
    user_id = _validated_user_id(user_id)
    with connect() as conn:
        rows = conn.execute(
            """
                SELECT id::text, stock_symbol, stock_name, exchange, transaction_type,
                       transaction_date, quantity, price, brokerage, other_charges, notes,
                       allocated_cost_basis, realized_pnl, created_at
            FROM virtual_transactions
            WHERE user_id = %s::uuid
            ORDER BY transaction_date DESC, created_at DESC
            """,
            (user_id,),
        ).fetchall()
    return [
        {"id": r[0], "symbol": r[1], "stock_name": r[2], "exchange": r[3],
         "transaction_type": r[4], "transaction_date": r[5], "quantity": float(r[6]),
         "price": float(r[7]), "brokerage": float(r[8]), "other_charges": float(r[9]),
         "notes": r[10],
         "allocated_cost_basis": float(r[11]) if r[11] is not None else None,
         "realized_pnl": float(r[12]) if r[12] is not None else None,
         "created_at": r[13]}
        for r in rows
    ]


def get_virtual_positions(user_id: str) -> list[dict[str, Any]]:
    user_id = _validated_user_id(user_id)
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT stock_symbol, stock_name, exchange, remaining_quantity, cost_basis, updated_at
            FROM virtual_positions
            WHERE user_id = %s::uuid AND remaining_quantity > 0
            ORDER BY stock_symbol
            """,
            (user_id,),
        ).fetchall()
    return [
        {"symbol": r[0], "stock_name": r[1], "exchange": r[2],
         "remaining_quantity": float(r[3]), "cost_basis": float(r[4]), "updated_at": r[5]}
        for r in rows
    ]


def clear_virtual_portfolio(user_id: str) -> dict[str, int]:
    """Delete all paper-trading positions and transactions for one authenticated user."""
    user_id = _validated_user_id(user_id)
    with connect(autocommit=False) as conn:
        tx_res = conn.execute(
            "DELETE FROM virtual_transactions WHERE user_id = %s::uuid",
            (user_id,),
        )
        pos_res = conn.execute(
            "DELETE FROM virtual_positions WHERE user_id = %s::uuid",
            (user_id,),
        )
        return {
            "transactions_deleted": int(tx_res.rowcount or 0),
            "positions_deleted": int(pos_res.rowcount or 0),
        }
