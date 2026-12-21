import sys
import types
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest

import market_data


class DashboardPerformanceTests(unittest.TestCase):
    def setUp(self):
        st.cache_data.clear()

    def test_authentication_page_fails_closed_without_database(self):
        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: ""
        stub_database.init_database = lambda: None

        with patch.dict(sys.modules, {"database": stub_database}):
            app = AppTest.from_file(
                str(Path(__file__).resolve().parents[1] / "dashboard.py")
            )
            app.run(timeout=30)

        self.assertFalse(app.exception, app.exception)
        self.assertTrue(
            any("require PostgreSQL" in error.value for error in app.error)
        )

    def test_saved_portfolio_tabs_render_scoped_holdings(self):
        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: "postgresql://test"
        stub_database.init_database = lambda: None
        stub_database.get_user_profile = lambda user_id: {
            "username": "qa",
            "full_name": "QA User",
        }
        stub_database.get_user_portfolio_imports = lambda user_id: {
            "STOCK": {
                "holdings": [
                    {
                        "name": "Example Equity",
                        "symbol": "EXAMPLE",
                        "quantity": 1.0,
                        "avg_price": 100.0,
                        "invested": 100.0,
                        "current_price": 110.0,
                        "current_value": 110.0,
                        "pnl": 10.0,
                        "quote_status": "statement",
                    },
                    {
                        "name": "Example ETF",
                        "symbol": "EXAMPLEBEES",
                        "quantity": 1.0,
                        "avg_price": 100.0,
                        "invested": 100.0,
                        "current_price": 90.0,
                        "current_value": 90.0,
                        "pnl": -10.0,
                        "quote_status": "statement",
                    },
                ],
                "uploaded_at": None,
                "refreshed_at": None,
                "source_as_of": None,
            },
            "MUTUAL_FUND": {
                "holdings": [
                    {
                        "name": "Example Fund",
                        "symbol": None,
                        "quantity": 1.0,
                        "avg_price": 100.0,
                        "invested": 100.0,
                        "current_price": 105.0,
                        "current_value": 105.0,
                        "pnl": 5.0,
                        "quote_status": "statement",
                    },
                ],
                "uploaded_at": None,
                "refreshed_at": None,
                "source_as_of": None,
            },
        }
        stub_database.get_latest_portfolio_ai_report = lambda user_id: None

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch.object(market_data.yf, "download", return_value=pd.DataFrame()),
        ):
            app = AppTest.from_file(
                str(Path(__file__).resolve().parents[1] / "dashboard.py")
            )
            app.session_state["user_id"] = str(uuid.uuid4())
            app.session_state["active_nav"] = "My Portfolio"
            app.run(timeout=30)

        self.assertFalse(app.exception, app.exception)
        self.assertEqual(len(app.dataframe), 4)

    def test_global_search_routes_to_manual_market_scan(self):
        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: "postgresql://test"
        stub_database.init_database = lambda: None
        stub_database.get_user_profile = lambda user_id: {
            "username": "qa",
            "full_name": "QA User",
        }
        stub_database.get_user_portfolio_imports = lambda user_id: {}
        stub_database.get_virtual_positions = lambda user_id: []
        analysis = Mock(return_value=pd.DataFrame())
        master = pd.DataFrame({"symbol": ["QAONLY123", "TCS"]})
        mf_response = Mock()
        mf_response.json.return_value = []

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch.object(market_data, "nse_security_master", return_value=master),
            patch.object(market_data, "analyse_symbols", analysis),
            patch.object(market_data.yf, "download", return_value=pd.DataFrame()),
            patch("requests.get", return_value=mf_response),
        ):
            app = AppTest.from_file(
                str(Path(__file__).resolve().parents[1] / "dashboard.py")
            )
            app.session_state["user_id"] = str(uuid.uuid4())
            app.run(timeout=30)

            self.assertFalse(app.exception, app.exception)
            self.assertEqual(analysis.call_count, 0)

            app.text_input(key="global_market_search").set_value("TCS").run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(app.session_state["active_nav"], "Market Intelligence")
            self.assertEqual(app.session_state["screener_search"], "TCS")
            self.assertEqual(analysis.call_count, 0)

            app.button(key="screener_scan_button").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(analysis.call_count, 1)

            app.selectbox(key="screener_asset_type").select("ETFs").run(timeout=30)
            app.text_input(key="screener_search").set_value("NIFTY").run(timeout=30)
            app.button(key="screener_scan_button").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(analysis.call_count, 2)
            analysis.assert_called_with(("NIFTYBEES",))

    def test_market_intelligence_scan_is_bounded_and_manual(self):
        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: "postgresql://test"
        stub_database.init_database = lambda: None
        stub_database.get_user_profile = lambda user_id: {
            "username": "qa",
            "full_name": "QA User",
        }
        stub_database.get_user_portfolio_imports = lambda user_id: {}
        stub_database.get_virtual_positions = lambda user_id: []
        analysis = Mock(return_value=pd.DataFrame())
        master = pd.DataFrame({"symbol": ["QAONLY123", "TCS"]})
        response = Mock()
        response.json.return_value = [{
            "schemeCode": 100027,
            "schemeName": "QA Equity Direct Growth",
            "isinGrowth": None,
            "isinDivReinvestment": None,
        }]
        nav_response = Mock()
        nav_response.json.return_value = {
            "status": "SUCCESS",
            "meta": {"scheme_name": "QA Equity Direct Growth"},
            "data": [
                {"date": "01-01-2025", "nav": "100.0"},
                {"date": "01-01-2026", "nav": "115.0"},
            ],
        }

        def _fake_get(url, *args, **kwargs):
            return nav_response if url.endswith("/100027") else response

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch.object(market_data, "nse_security_master", return_value=master),
            patch.object(market_data, "analyse_symbols", analysis),
            patch("requests.get", side_effect=_fake_get),
            patch.object(market_data.yf, "download", return_value=pd.DataFrame()),
        ):
            app = AppTest.from_file(
                str(Path(__file__).resolve().parents[1] / "dashboard.py")
            )
            app.session_state["user_id"] = str(uuid.uuid4())
            app.session_state["active_nav"] = "Market Intelligence"
            app.run(timeout=30)

            self.assertFalse(app.exception, app.exception)
            self.assertFalse(any("Error loading mutual fund data" in err.value for err in app.error))
            self.assertEqual(
                app.selectbox(key="screener_scan_size").options,
                ["50", "100", "200"],
            )
            self.assertEqual(analysis.call_count, 0)

            app.text_input(key="mf_search_query").set_value("QA Equity").run(timeout=30)
            app.button(key="mf_show_nav").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertTrue(any(m.label == "1Y return" and m.value == "+15.00%" for m in app.metric))

            app.text_input(key="screener_search").set_value("QAONLY123").run(timeout=30)
            app.button(key="screener_scan_button").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(analysis.call_count, 1)

            app.text_input(key="screener_search").set_value("TCS").run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(analysis.call_count, 1)

    def test_watchlist_batches_live_prices_and_formats_ist(self):
        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: "postgresql://test"
        stub_database.init_database = lambda: None
        stub_database.get_user_profile = lambda user_id: {
            "username": "qa",
            "full_name": "QA User",
            "risk_profile": "MODERATE",
        }
        stub_database.get_watchlist = lambda user_id: [
            {
                "id": str(uuid.uuid4()),
                "symbol": "TCS",
                "asset_name": "TCS",
                "asset_type": "STOCK",
                "notes": "Watch dip",
                "target_buy_price": 3200.0,
                "added_at": pd.Timestamp("2026-12-20T03:00:00Z"),
            },
            {
                "id": str(uuid.uuid4()),
                "symbol": "INFY",
                "asset_name": "INFY",
                "asset_type": "STOCK",
                "notes": "",
                "target_buy_price": 1500.0,
                "added_at": pd.Timestamp("2026-12-20T04:00:00Z"),
            },
        ]
        stub_database.remove_watchlist_item = Mock()

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch.object(market_data.yf, "download", return_value=pd.DataFrame()),
            patch("ui.data.live_prices", return_value=pd.Series({"TCS": 3500.0, "INFY": 1600.0})) as lp,
        ):
            app = AppTest.from_file(
                str(Path(__file__).resolve().parents[1] / "dashboard.py")
            )
            app.session_state["user_id"] = str(uuid.uuid4())
            app.session_state["active_nav"] = "Watchlist"
            app.run(timeout=30)

        self.assertFalse(app.exception, app.exception)
        lp.assert_called_once_with(("INFY", "TCS"))
        df = app.dataframe[0].value
        self.assertIn("Added (IST)", df.columns)
        self.assertTrue(df["Added (IST)"].str.endswith("IST").all())

    def test_settings_persists_profile_updates(self):
        saved = {"username": "qa", "full_name": "QA User", "risk_profile": "MODERATE"}
        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: "postgresql://test"
        stub_database.init_database = lambda: None
        stub_database.get_user_profile = lambda user_id: dict(saved)

        def _update(user_id, full_name, risk_profile):
            saved["full_name"] = full_name
            saved["risk_profile"] = risk_profile
            return dict(saved)

        stub_database.update_user_profile = Mock(side_effect=_update)

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch.object(market_data.yf, "download", return_value=pd.DataFrame()),
        ):
            app = AppTest.from_file(
                str(Path(__file__).resolve().parents[1] / "dashboard.py")
            )
            app.session_state["user_id"] = str(uuid.uuid4())
            app.session_state["active_nav"] = "Settings"
            app.run(timeout=30)

            self.assertFalse(app.exception, app.exception)
            app.text_input[1].set_value("Updated Investor")
            app.selectbox[0].select("AGGRESSIVE")
            app.button(key="FormSubmitter:settings_profile_form-Save profile settings").click().run(timeout=30)

        self.assertFalse(app.exception, app.exception)
        stub_database.update_user_profile.assert_called_once()
        self.assertEqual(app.session_state["full_name"], "Updated Investor")
        self.assertEqual(app.session_state["risk_profile"], "AGGRESSIVE")

    def test_floating_dock_and_quick_actions_route_properly(self):
        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: "postgresql://test"
        stub_database.init_database = lambda: None
        stub_database.get_user_profile = lambda user_id: {
            "username": "qa",
            "full_name": "QA User",
            "risk_profile": "MODERATE",
        }
        stub_database.get_user_portfolio_imports = lambda user_id: {}
        stub_database.get_virtual_positions = lambda user_id: []
        stub_database.get_virtual_transactions = lambda user_id: []
        stub_database.get_watchlist = lambda user_id: []

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch.object(market_data.yf, "download", return_value=pd.DataFrame()),
        ):
            app = AppTest.from_file(
                str(Path(__file__).resolve().parents[1] / "dashboard.py")
            )
            app.session_state["user_id"] = str(uuid.uuid4())
            app.session_state["active_nav"] = "Dashboard"
            app.run(timeout=30)

            self.assertFalse(app.exception, app.exception)
            app.button(key="dash_qa_virtual").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(app.session_state["active_nav"], "Virtual Portfolio")

            app.button(key="dock_Watchlist").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(app.session_state["active_nav"], "Watchlist")

    def test_virtual_auto_buy_fetches_live_price_and_records_paper_trade(self):
        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: "postgresql://test"
        stub_database.init_database = lambda: None
        stub_database.get_user_profile = lambda user_id: {
            "username": "qa",
            "full_name": "QA User",
            "risk_profile": "MODERATE",
        }
        stub_database.get_virtual_positions = lambda user_id: []
        stub_database.get_virtual_transactions = lambda user_id: []
        stub_database.virtual_buy = Mock(return_value="tx-1")
        analysis_df = pd.DataFrame([{
            "symbol": "TCS",
            "price": 3450.0,
            "ma20": 3400.0,
            "ma50": 3300.0,
            "ma200": 3200.0,
            "rsi": 57.0,
            "macd": 12.0,
            "macd_signal": 8.0,
            "volatility_pct": 18.0,
            "bollinger_width": 0.09,
            "volume_ratio": 1.3,
            "return_1m_pct": 5.0,
            "return_3m_pct": 9.0,
            "return_6m_pct": 16.0,
            "return_1y_pct": 22.0,
            "atr": 45.0,
            "score": 28,
        }])

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch.object(market_data.yf, "download", return_value=pd.DataFrame()),
            patch("ui.data.live_price_for_exchange", return_value=3450.0) as price_fn,
            patch("ui.data.analyse", return_value=analysis_df),
        ):
            app = AppTest.from_file(
                str(Path(__file__).resolve().parents[1] / "dashboard.py")
            )
            app.session_state["user_id"] = str(uuid.uuid4())
            app.session_state["active_nav"] = "Virtual Portfolio"
            app.run(timeout=30)

            self.assertFalse(app.exception, app.exception)
            app.text_input(key="auto_buy_symbol").set_value("tcs")
            app.number_input(key="auto_buy_quantity").set_value(3)
            app.button(key="FormSubmitter:virtual_auto_buy_form-Analyze live price & auto-buy (paper)").click().run(timeout=30)

        self.assertFalse(app.exception, app.exception)
        price_fn.assert_called_once_with("TCS", "NSE")
        stub_database.virtual_buy.assert_called_once()
        args = stub_database.virtual_buy.call_args.args
        self.assertEqual(args[1], "TCS")
        self.assertEqual(args[3], "NSE")
        self.assertEqual(args[5], 3.0)
        self.assertEqual(args[6], 3450.0)


if __name__ == "__main__":
    unittest.main()
