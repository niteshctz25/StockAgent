import sys
import types
import unittest
import uuid
from unittest.mock import Mock, patch

import pandas as pd
from streamlit.testing.v1 import AppTest

import market_data


class DashboardPerformanceTests(unittest.TestCase):
    def test_stock_scan_runs_only_when_clicked_and_persists_results(self):
        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: "postgresql://test"
        stub_database.init_database = lambda: None
        stub_database.get_user_profile = lambda user_id: {
            "username": "qa",
            "full_name": "QA User",
        }
        analysis = Mock(return_value=pd.DataFrame())
        master = pd.DataFrame({"symbol": ["QAONLY123", "TCS"]})

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch.object(market_data, "nse_security_master", return_value=master),
            patch.object(market_data, "analyse_symbols", analysis),
        ):
            app = AppTest.from_file("dashboard.py")
            app.session_state["user_id"] = str(uuid.uuid4())
            app.session_state["active_nav"] = "Stocks"
            app.run(timeout=30)

            self.assertFalse(app.exception, app.exception)
            self.assertEqual(analysis.call_count, 0)

            app.button(key="stock_scan_button").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(analysis.call_count, 1)

            app.text_input(key="stock_search").set_value("TCS").run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(analysis.call_count, 1)

    def test_market_intelligence_scan_is_bounded_and_manual(self):
        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: "postgresql://test"
        stub_database.init_database = lambda: None
        stub_database.get_user_profile = lambda user_id: {
            "username": "qa",
            "full_name": "QA User",
        }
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
            app = AppTest.from_file("dashboard.py")
            app.session_state["user_id"] = str(uuid.uuid4())
            app.session_state["active_nav"] = "Market Intelligence"
            app.run(timeout=30)

            self.assertFalse(app.exception, app.exception)
            self.assertEqual(
                app.selectbox(key="screener_scan_size").options,
                ["50", "100", "200"],
            )
            self.assertEqual(analysis.call_count, 0)

            app.text_input(key="screener_search").set_value("TCS").run(timeout=30)
            app.button(key="screener_scan_button").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(analysis.call_count, 1)

            app.text_input(key="screener_search").set_value("QAONLY123").run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(analysis.call_count, 1)


if __name__ == "__main__":
    unittest.main()
