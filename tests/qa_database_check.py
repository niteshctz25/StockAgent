import os
import sys
import types
import unittest
from contextlib import contextmanager
from datetime import date
from unittest.mock import Mock, patch


_psycopg_stub = types.ModuleType("psycopg")
_psycopg_stub.errors = types.SimpleNamespace(UniqueViolation=type("UniqueViolation", (Exception,), {}))
sys.modules["psycopg"] = _psycopg_stub
_psycopg_pool_stub = types.ModuleType("psycopg_pool")
_psycopg_pool_stub.ConnectionPool = type("ConnectionPool", (), {})
sys.modules["psycopg_pool"] = _psycopg_pool_stub

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
import database


class _Result:
    def __init__(self, row=None, rowcount=1):
        self.row = row
        self.rowcount = rowcount

    def fetchone(self):
        return self.row


class _Connection:
    def __init__(self, fail_action=False):
        self.calls = []
        self.committed = False
        self.fail_action = fail_action
        self.transaction_started = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.committed = exc_type is None
        return False

    @contextmanager
    def transaction(self):
        self.transaction_started = True
        yield

    def execute(self, query, params=()):
        self.calls.append((query, params))
        if "INSERT INTO portfolio_imports" in query:
            return _Result(("saved-hash",))
        if self.fail_action and "INSERT INTO user_actions" in query:
            raise RuntimeError("simulated action insert failure")
        if "SELECT stock_name, remaining_quantity, cost_basis" in query:
            return _Result(("Reliance Industries", 4.0, 400.0))
        if "SELECT remaining_quantity, cost_basis" in query:
            return _Result(None)
        if "SELECT 1 FROM analysis_history" in query:
            return _Result((1,))
        if "SELECT 1 FROM portfolio_snapshots" in query:
            return _Result(None)
        if "RETURNING id::text" in query:
            return _Result(("transaction-id",))
        return _Result()


class _OwnedSnapshotConnection(_Connection):
    def execute(self, query, params=()):
        if "SELECT 1 FROM portfolio_snapshots" in query:
            self.calls.append((query, params))
            return _Result((1,))
        return super().execute(query, params)


class _Pool:
    def __init__(self, connection):
        self._connection = connection

    @contextmanager
    def connection(self):
        with self._connection:
            yield self._connection


class DatabasePersistenceTests(unittest.TestCase):
    user_id = "6a34206d-70e8-455b-a5cc-b574108658c6"
    analysis_id = "201bf66e-6a42-4780-85d8-6c8c0aac3f98"

    def test_virtual_buy_logs_action_in_same_transaction(self):
        connection = _Connection()
        with patch.object(database, "connect", return_value=connection):
            database.virtual_buy(
                self.user_id, "reliance", "Reliance Industries", "NSE",
                date(2026, 1, 2), 2, 100, notes="test purchase",
            )

        action_calls = [call for call in connection.calls if "INSERT INTO user_actions" in call[0]]
        self.assertEqual(len(action_calls), 1)
        self.assertEqual(action_calls[0][1][3], "BUY")
        self.assertTrue(connection.committed)

    def test_virtual_sell_logs_action_in_same_transaction(self):
        connection = _Connection()
        with patch.object(database, "connect", return_value=connection):
            database.virtual_sell(
                self.user_id, "RELIANCE", "NSE", date(2026, 1, 3), 1, 120,
            )

        action_calls = [call for call in connection.calls if "INSERT INTO user_actions" in call[0]]
        self.assertEqual(len(action_calls), 1)
        self.assertEqual(action_calls[0][1][3], "SELL")
        self.assertTrue(connection.committed)

    def test_action_failure_rolls_back_virtual_buy_transaction(self):
        connection = _Connection(fail_action=True)
        with patch.object(database, "connect", return_value=connection):
            with self.assertRaisesRegex(RuntimeError, "simulated"):
                database.virtual_buy(
                    self.user_id, "TCS", "TCS", "NSE",
                    date(2026, 1, 2), 1, 100,
                )

        self.assertTrue(any("INSERT INTO virtual_transactions" in call[0] for call in connection.calls))
        self.assertFalse(connection.committed)

    def test_watchlist_change_logs_one_action_in_same_transaction(self):
        connection = _Connection()
        with patch.object(database, "connect", return_value=connection):
            database.add_watchlist_item(self.user_id, "TCS")

        action_calls = [call for call in connection.calls if "INSERT INTO user_actions" in call[0]]
        self.assertEqual(len(action_calls), 1)
        self.assertEqual(action_calls[0][1][3], "WATCH")
        self.assertTrue(connection.committed)

    def test_linked_action_is_persisted_after_ownership_check(self):
        connection = _Connection()
        with patch.object(database, "connect", return_value=connection):
            database.record_user_action(
                self.user_id, "TCS", "STOCK", "BUY", 1, 100,
                self.analysis_id, "following analysis",
            )

        action_call = next(
            call for call in connection.calls if "INSERT INTO user_actions" in call[0]
        )
        self.assertIn("linked_analysis_id", action_call[0])
        self.assertEqual(action_call[1][6], self.analysis_id)

    def test_analysis_rejects_another_users_snapshot(self):
        connection = _Connection()
        with patch.object(database, "connect", return_value=connection):
            with self.assertRaisesRegex(ValueError, "does not belong to this user"):
                database.save_analysis(
                    self.user_id, self.analysis_id, "TCS", "STOCK",
                    100, 110, 120, 130, "BUY", 75,
                )

        self.assertFalse(any("INSERT INTO analysis_history" in call[0] for call in connection.calls))

    def test_invalid_virtual_trade_is_rejected_before_database_access(self):
        with patch.object(database, "connect") as connect:
            with self.assertRaisesRegex(ValueError, "finite number"):
                database.virtual_buy(
                    self.user_id, "TCS", "TCS", "NSE",
                    date(2026, 1, 2), 1, float("nan"),
                )
        connect.assert_not_called()

    def test_pooled_connection_uses_transaction_for_multi_write_scope(self):
        connection = _Connection()
        pool = _Pool(connection)
        with (
            patch.object(database, "database_url", return_value="postgresql://test"),
            patch.object(database, "_connection_pool", pool),
            patch.object(database, "_connection_pool_url", "postgresql://test"),
            database.connect(autocommit=False) as conn,
        ):
            self.assertIs(conn, connection)

        self.assertTrue(connection.transaction_started)

    def test_pool_is_created_once_with_bounded_size(self):
        pool = Mock()
        with (
            patch.object(database, "database_url", return_value="postgresql://test"),
            patch.object(database, "ConnectionPool", return_value=pool) as factory,
            patch.object(database, "_connection_pool", None),
            patch.object(database, "_connection_pool_url", None),
        ):
            first = database._get_connection_pool()
            second = database._get_connection_pool()

        self.assertIs(first, second)
        factory.assert_called_once_with(
            conninfo="postgresql://test",
            min_size=1,
            max_size=5,
            timeout=10,
            max_idle=300,
            reconnect_timeout=30,
            kwargs={"autocommit": True},
            open=False,
            check=factory.check_connection,
        )
        pool.open.assert_called_once_with(wait=False)

    def test_portfolio_import_is_scoped_to_user_and_asset_type(self):
        connection = _Connection()
        holdings = [{
            "symbol": "TCS",
            "name": "TCS",
            "asset_type": "STOCK",
            "isin": "INE467B01029",
            "quantity": 1,
            "avg_price": 100,
            "invested": 100,
            "current_price": 110,
            "current_value": 110,
            "pnl": 10,
            "quote_status": "statement",
        }]

        with patch.object(database, "connect", return_value=connection):
            changed = database.save_user_portfolio_import(
                self.user_id, "STOCK", holdings, "a" * 64
            )

        self.assertTrue(changed)
        insert = next(
            call for call in connection.calls if "INSERT INTO portfolio_imports" in call[0]
        )
        self.assertIn("ON CONFLICT (user_id, asset_type)", insert[0])
        self.assertIn("portfolio_imports.refreshed_at IS NOT NULL", insert[0])
        self.assertEqual(insert[1][0:2], (self.user_id, "STOCK"))

    def test_ai_report_persists_one_year_target_in_user_scope(self):
        connection = _OwnedSnapshotConnection()
        snapshot_id = "201bf66e-6a42-4780-85d8-6c8c0aac3f98"
        recommendation = {
            "symbol": "TCS",
            "name": "TCS",
            "asset_type": "STOCK",
            "held": True,
            "current_price": 100,
            "recommendation": "HOLD",
            "confidence_score": 65,
            "rationale": "Mixed indicators.",
            "intraday_action": "NO_SIGNAL",
            "entry_price": None,
            "stop_loss": None,
            "target_1m": 105,
            "target_2m": 108,
            "target_3m": 110,
            "target_6m": 115,
            "target_1y": 125,
        }

        with patch.object(database, "connect", return_value=connection):
            database.save_portfolio_ai_report(
                self.user_id, snapshot_id, "MORNING", "Market summary",
                [recommendation],
            )

        insert = next(
            call for call in connection.calls if "INSERT INTO analysis_history" in call[0]
        )
        self.assertIn("target_1y", insert[0])
        self.assertEqual(insert[1][8], 125)
        self.assertEqual(insert[1][0], self.user_id)

    def test_update_user_profile_validates_and_scopes_by_user(self):
        with patch.object(database, "connect") as connect:
            with self.assertRaisesRegex(ValueError, "risk profile"):
                database.update_user_profile(self.user_id, "Investor", "INVALID")
            with self.assertRaisesRegex(ValueError, "full name"):
                database.update_user_profile(self.user_id, "   ", "MODERATE")
        connect.assert_not_called()

        class _ProfileConnection(_Connection):
            def execute(self, query, params=()):
                self.calls.append((query, params))
                return _Result(("qa", "Updated Investor", "AGGRESSIVE"))

        connection = _ProfileConnection()
        with patch.object(database, "connect", return_value=connection):
            result = database.update_user_profile(
                self.user_id, "  Updated Investor  ", "aggressive"
            )

        self.assertEqual(result["full_name"], "Updated Investor")
        self.assertEqual(result["risk_profile"], "AGGRESSIVE")
        update_call = connection.calls[0]
        self.assertIn("WHERE user_id = %s::uuid", update_call[0])
        self.assertEqual(update_call[1], ("Updated Investor", "AGGRESSIVE", self.user_id))

    def test_virtual_trades_lock_position_rows(self):
        buy_conn = _Connection()
        sell_conn = _Connection()
        with patch.object(database, "connect", return_value=buy_conn):
            database.virtual_buy(
                self.user_id, "RELIANCE", "Reliance", "NSE", date(2026, 1, 2), 1, 100
            )
        with patch.object(database, "connect", return_value=sell_conn):
            database.virtual_sell(
                self.user_id, "RELIANCE", "NSE", date(2026, 1, 3), 1, 110
            )

        self.assertTrue(any("FOR UPDATE" in call[0] for call in buy_conn.calls))
        self.assertTrue(any("FOR UPDATE" in call[0] for call in sell_conn.calls))

    def test_clear_virtual_portfolio_is_user_scoped(self):
        connection = _Connection()
        with patch.object(database, "connect", return_value=connection):
            result = database.clear_virtual_portfolio(self.user_id)

        self.assertEqual(result["transactions_deleted"], 1)
        self.assertEqual(result["positions_deleted"], 1)
        sql_text = "\n".join(call[0] for call in connection.calls)
        self.assertIn("DELETE FROM virtual_transactions WHERE user_id = %s::uuid", sql_text)
        self.assertIn("DELETE FROM virtual_positions WHERE user_id = %s::uuid", sql_text)
        self.assertNotIn("portfolio_imports", sql_text)
        self.assertNotIn("watchlist", sql_text)
        self.assertTrue(connection.committed)

    def test_startup_migration_never_deletes_virtual_portfolio_data(self):
        class _MigrationConn(_Connection):
            def __init__(self, applied=False):
                super().__init__()
                self.applied = applied

            def execute(self, query, params=()):
                self.calls.append((query, params))
                if "SELECT 1 FROM app_migrations" in query:
                    return _Result((1,) if self.applied else None)
                return _Result()

        first_conn = _MigrationConn(applied=False)
        database._apply_one_time_migrations(first_conn)
        first_sql = "\n".join(c[0] for c in first_conn.calls).upper()
        self.assertNotIn("DELETE FROM", first_sql)
        self.assertNotIn("TRUNCATE", first_sql)
        self.assertNotIn("DROP TABLE", first_sql)
        self.assertIn("INSERT INTO APP_MIGRATIONS", first_sql)

        second_conn = _MigrationConn(applied=True)
        database._apply_one_time_migrations(second_conn)
        self.assertEqual(len(second_conn.calls), 1)

    def test_create_validate_rotate_and_revoke_user_session(self):
        from datetime import datetime, timedelta, timezone

        class _SessionConn(_Connection):
            def execute(self, query, params=()):
                self.calls.append((query, params))
                if "INSERT INTO user_sessions" in query:
                    return _Result(("new-session-id", datetime.now(timezone.utc) + timedelta(days=14)))
                if "FROM user_sessions s" in query:
                    now_utc = datetime.now(timezone.utc)
                    return _Result((
                        "sess-1",
                        self.user_id_val,
                        now_utc - timedelta(hours=30),
                        now_utc - timedelta(hours=2),
                        now_utc + timedelta(days=10),
                        "nitesh",
                        "Nitesh",
                        "MODERATE",
                        "USER",
                        now_utc - timedelta(days=20),
                        now_utc - timedelta(hours=2),
                    ))
                if "SELECT id::text, user_id::text" in query:
                    return _Result(("sess-1", self.user_id_val))
                return _Result(rowcount=1)

        conn = _SessionConn()
        conn.user_id_val = self.user_id
        with (
            patch.object(database, "database_url", return_value="postgresql://test"),
            patch.object(database, "connect", return_value=conn),
        ):
            created = database.create_user_session(self.user_id, user_agent="Mozilla/5.0")
            raw_token = created["token"]
            self.assertGreaterEqual(len(raw_token), 32)
            # Only SHA-256 hex digest is passed to PostgreSQL, never the raw token
            insert_params = next(c[1] for c in conn.calls if "INSERT INTO user_sessions" in c[0])
            self.assertNotEqual(insert_params[1], raw_token)
            self.assertEqual(len(insert_params[1]), 64)

            validated = database.validate_user_session(raw_token)
            self.assertIsNotNone(validated)
            self.assertEqual(validated["user_id"], self.user_id)
            self.assertTrue(validated["should_rotate"])
            self.assertEqual(validated["profile"]["username"], "nitesh")

            rotated = database.rotate_user_session(raw_token, user_agent="Mozilla/5.0")
            self.assertIsNotNone(rotated)
            self.assertNotEqual(rotated["token"], raw_token)
            self.assertTrue(any("FOR UPDATE" in c[0] for c in conn.calls))

            self.assertTrue(database.revoke_user_session(rotated["token"]))
            self.assertEqual(database.revoke_all_user_sessions(self.user_id), 1)
            self.assertIsNone(database.validate_user_session("short"))

    def test_auth_rate_limiting_and_hashed_keys(self):
        class _RateConn(_Connection):
            def __init__(self, count_val=0):
                super().__init__()
                self.count_val = count_val

            def execute(self, query, params=()):
                self.calls.append((query, params))
                if "SELECT COUNT(*)" in query:
                    return _Result((self.count_val,))
                return _Result()

        with (
            patch.object(database, "database_url", return_value="postgresql://test"),
            patch.object(database, "connect", return_value=_RateConn(count_val=5)),
        ):
            self.assertTrue(database.is_auth_rate_limited("nitesh", "203.0.113.10"))

        with (
            patch.object(database, "database_url", return_value="postgresql://test"),
            patch.object(database, "connect", return_value=_RateConn(count_val=1)),
        ):
            self.assertFalse(database.is_auth_rate_limited("nitesh", "203.0.113.10"))

        rec_conn = _RateConn()
        with (
            patch.object(database, "database_url", return_value="postgresql://test"),
            patch.object(database, "connect", return_value=rec_conn),
        ):
            database.record_auth_attempt("nitesh", "203.0.113.10", succeeded=True)
        sql_text = "\n".join(c[0] for c in rec_conn.calls)
        # Never touches portfolio or virtual tables
        self.assertNotIn("virtual_", sql_text)
        self.assertNotIn("portfolio_", sql_text)
        # Never persists raw username or IP address
        params_flat = [str(p) for _, params in rec_conn.calls for p in params]
        self.assertNotIn("nitesh", params_flat)
        self.assertNotIn("203.0.113.10", params_flat)

    def test_authenticate_user_equalizes_unknown_and_oversized_password(self):
        class _NoUserConn(_Connection):
            def execute(self, query, params=()):
                self.calls.append((query, params))
                return _Result(None)

        with (
            patch.object(database, "database_url", return_value="postgresql://test"),
            patch.object(database, "connect", return_value=_NoUserConn()),
            patch.object(database, "verify_password", return_value=False) as verify_fn,
            patch.object(database, "_dummy_password_hash", return_value="$2b$12$dummy"),
        ):
            self.assertIsNone(database.authenticate_user("unknown_user", "secret123456"))
            self.assertEqual(verify_fn.call_count, 1)
            self.assertIsNone(database.authenticate_user("nitesh", "x" * 80))
            self.assertEqual(verify_fn.call_count, 2)


if __name__ == "__main__":
    unittest.main()
