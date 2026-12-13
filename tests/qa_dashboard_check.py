import sys
import types
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd
from streamlit.testing.v1 import AppTest

import market_data


class DashboardPerformanceTests(unittest.TestCase):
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

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch.object(market_data, "nse_security_master", return_value=master),
            patch.object(market_data, "analyse_symbols", analysis),
            patch.object(market_data.yf, "download", return_value=pd.DataFrame()),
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
            "schemeCode": "1",
            "schemeName": "QA Fund",
            "category": "Equity",
            "returns": 1.0,
            "risk": "Moderate",
            "nav": 100.0,
        }]

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch.object(market_data, "nse_security_master", return_value=master),
            patch.object(market_data, "analyse_symbols", analysis),
            patch("requests.get", return_value=response),
        ):
            app = AppTest.from_file(
                str(Path(__file__).resolve().parents[1] / "dashboard.py")
            )
            app.session_state["user_id"] = str(uuid.uuid4())
            app.session_state["active_nav"] = "Market Intelligence"
            app.run(timeout=30)

            self.assertFalse(app.exception, app.exception)
            self.assertEqual(
                app.selectbox(key="screener_scan_size").options,
                ["50", "100", "200"],
            )
            self.assertEqual(analysis.call_count, 0)

            app.text_input(key="screener_search").set_value("QAONLY123").run(timeout=30)
            app.button(key="screener_scan_button").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(analysis.call_count, 1)

            app.text_input(key="screener_search").set_value("TCS").run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(analysis.call_count, 1)


if __name__ == "__main__":
    unittest.main()
