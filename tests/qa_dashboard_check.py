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
            # Mutual fund search must not be mixed onto the Stocks tab
            self.assertFalse(any(t.key == "mf_search_query" for t in app.text_input))
            self.assertEqual(analysis.call_count, 0)

            # Switch to independent Mutual Funds tab
            app.button(key="mi_tab_funds").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(app.session_state["mi_active_tab"], "Mutual Funds")
            self.assertFalse(any(s.key == "screener_scan_size" for s in app.selectbox))

            app.text_input(key="mf_search_query").set_value("QA Equity").run(timeout=30)
            app.button(key="mf_show_nav").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertTrue(any(m.label == "1Y return" and m.value == "+15.00%" for m in app.metric))

            # Switch back to Stocks tab and verify bounded manual scan
            app.button(key="mi_tab_stocks").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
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

    def test_sidebar_nav_and_quick_actions_route_without_redundant_dock(self):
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
            self.assertFalse(any(btn.key == "dock_Watchlist" for btn in app.button))
            app.button(key="dash_qa_virtual").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(app.session_state["active_nav"], "Virtual Portfolio")

            app.button(key="nav_Watchlist").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(app.session_state["active_nav"], "Watchlist")

    def test_virtual_portfolio_empty_state_and_clear_history(self):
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
        stub_database.clear_virtual_portfolio = Mock(
            return_value={"transactions_deleted": 2, "positions_deleted": 1}
        )

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch.object(market_data.yf, "download", return_value=pd.DataFrame()),
        ):
            app = AppTest.from_file(
                str(Path(__file__).resolve().parents[1] / "dashboard.py")
            )
            app.session_state["user_id"] = str(uuid.uuid4())
            app.session_state["active_nav"] = "Virtual Portfolio"
            app.run(timeout=30)

            self.assertFalse(app.exception, app.exception)
            self.assertTrue(
                any("Start Fresh" in block.value for block in app.markdown)
            )
            # No zero-clutter KPI metrics shown when empty
            self.assertEqual(len(app.metric), 0)

            # Populate one virtual trade and confirm Clear button calls DB helper
            stub_database.get_virtual_positions = lambda user_id: [{
                "symbol": "TCS", "stock_name": "TCS", "exchange": "NSE",
                "remaining_quantity": 2.0, "cost_basis": 6800.0,
            }]
            stub_database.get_virtual_transactions = lambda user_id: [{
                "symbol": "TCS", "stock_name": "TCS", "exchange": "NSE",
                "transaction_type": "BUY", "transaction_date": "2026-12-20",
                "quantity": 2.0, "price": 3400.0, "brokerage": 0.0, "other_charges": 0.0,
                "notes": "seed", "realized_pnl": None, "created_at": "2026-12-20T03:00:00Z",
            }]
            app.run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            app.checkbox(key="confirm_clear_virtual_history").check().run(timeout=30)
            app.button(key="clear_virtual_history_btn").click().run(timeout=30)

        self.assertFalse(app.exception, app.exception)
        stub_database.clear_virtual_portfolio.assert_called_once()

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

    def test_clicking_sector_opens_detail_and_analyzes_top_10(self):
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
        sample_df = pd.DataFrame([{
            "symbol": sym,
            "price": 1000.0 + idx * 50,
            "today_pct": 1.2,
            "ma20": 980.0,
            "ma50": 950.0,
            "ma200": 900.0,
            "rsi": 55.0,
            "macd": 2.0,
            "macd_signal": 1.0,
            "volatility_pct": 22.0,
            "bollinger_width": 0.1,
            "volume_ratio": 1.3,
            "return_1m_pct": 4.0,
            "return_3m_pct": 8.0,
            "return_6m_pct": 15.0,
            "return_1y_pct": 25.0,
            "atr": 20.0,
            "score": 25,
            "date": "2026-12-21",
        } for idx, (sym, _, _) in enumerate(market_data.SECTOR_BASKETS["Defence"]["stocks"])])
        analysis = Mock(return_value=sample_df)
        master = pd.DataFrame({"symbol": ["HAL", "BEL"]})

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch.object(market_data, "nse_security_master", return_value=master),
            patch.object(market_data, "analyse_symbols", analysis),
            patch.object(market_data, "stock_market_caps", return_value={"HAL": 3.1e12}),
            patch.object(market_data.yf, "download", return_value=pd.DataFrame()),
        ):
            app = AppTest.from_file(
                str(Path(__file__).resolve().parents[1] / "dashboard.py")
            )
            app.session_state["user_id"] = str(uuid.uuid4())
            app.session_state["active_nav"] = "Market Intelligence"
            app.run(timeout=30)

            self.assertFalse(app.exception, app.exception)
            # Click Defence sector card button
            app.button(key="sec_open_Defence").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(app.session_state["selected_sector"], "Defence")

            # Run 12-factor Top 10 analysis for Defence
            app.button(key="sec_analyze_Defence").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            analysis.assert_called_once()
            self.assertEqual(len(analysis.call_args.args[0]), 10)
            self.assertTrue(any(btn.key == "sec_defence_details_HAL" for btn in app.button))

            # Navigate back to all 12 sectors
            app.button(key="sec_back_all").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertNotIn("selected_sector", app.session_state)

    def test_virtual_portfolio_refresh_button_updates_prices_and_pnl(self):
        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: "postgresql://test"
        stub_database.init_database = lambda: None
        stub_database.get_user_profile = lambda user_id: {
            "username": "qa",
            "full_name": "QA User",
            "risk_profile": "MODERATE",
        }
        stub_database.get_virtual_positions = lambda user_id: [
            {
                "symbol": "TCS", "stock_name": "TCS", "exchange": "NSE",
                "remaining_quantity": 2.0, "cost_basis": 6800.0,
            },
            {
                "symbol": "RELIANCE", "stock_name": "Reliance", "exchange": "BSE",
                "remaining_quantity": 1.0, "cost_basis": 2800.0,
            },
        ]
        stub_database.get_virtual_transactions = lambda user_id: [{
            "symbol": "TCS", "stock_name": "TCS", "exchange": "NSE",
            "transaction_type": "BUY", "transaction_date": "2026-12-20",
            "quantity": 2.0, "price": 3400.0, "brokerage": 0.0, "other_charges": 0.0,
            "notes": "", "realized_pnl": None, "created_at": "2026-12-20T03:00:00Z",
        }]
        initial_quotes = {("TCS", "NSE"): 3400.0, ("RELIANCE", "BSE"): 2800.0}
        refreshed_quotes = {("TCS", "NSE"): 3600.0, ("RELIANCE", "BSE"): 3000.0}

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch.object(market_data.yf, "download", return_value=pd.DataFrame()),
            patch("ui.data.cached_prices_by_exchange", return_value=initial_quotes),
            patch("ui.virtual_portfolio.fresh_prices_by_exchange", return_value=refreshed_quotes) as fresh_fn,
        ):
            app = AppTest.from_file(
                str(Path(__file__).resolve().parents[1] / "dashboard.py")
            )
            app.session_state["user_id"] = str(uuid.uuid4())
            app.session_state["active_nav"] = "Virtual Portfolio"
            app.run(timeout=30)

            self.assertFalse(app.exception, app.exception)
            app.button(key="virtual_refresh_prices").click().run(timeout=30)

        self.assertFalse(app.exception, app.exception)
        fresh_fn.assert_called_once_with((("RELIANCE", "BSE"), ("TCS", "NSE")))
        # Invested: 6800 + 2800 = 9600; Refreshed value: 7200 + 3000 = 10200; Unrealized P&L: +600
        self.assertTrue(any(m.label == "Current value" and m.value == "₹10,200" for m in app.metric))
        self.assertTrue(any(m.label == "Unrealized P&L" and m.value == "₹600" for m in app.metric))
        holdings_df = app.dataframe[0].value
        self.assertIn("Price source", holdings_df.columns)
        self.assertTrue((holdings_df["Price source"] == "Yahoo Finance").all())

    def test_cookie_session_restores_user_on_cold_load_and_rotates_token(self):
        restored_user_id = str(uuid.uuid4())
        valid_token = "A" * 43
        rotated_token = "B" * 43
        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: "postgresql://test"
        stub_database.init_database = lambda: None
        stub_database.validate_user_session = Mock(return_value={
            "session_id": "sess-1",
            "user_id": restored_user_id,
            "created_at": pd.Timestamp("2026-12-20T00:00:00Z"),
            "last_seen_at": pd.Timestamp("2026-12-24T00:00:00Z"),
            "expires_at": pd.Timestamp("2027-01-05T00:00:00Z"),
            "should_rotate": True,
            "profile": {
                "username": "nitesh",
                "full_name": "Nitesh",
                "risk_profile": "MODERATE",
                "role": "USER",
                "created_at": pd.Timestamp("2026-12-01T00:00:00Z"),
                "last_login_at": pd.Timestamp("2026-12-24T00:00:00Z"),
            },
        })
        stub_database.rotate_user_session = Mock(return_value={
            "session_id": "sess-2",
            "user_id": restored_user_id,
            "token": rotated_token,
            "expires_at": pd.Timestamp("2027-01-07T00:00:00Z"),
            "max_age_seconds": 14 * 86400,
        })
        stub_database.get_user_profile = lambda user_id: {
            "username": "nitesh",
            "full_name": "Nitesh",
            "risk_profile": "MODERATE",
            "role": "USER",
        }
        stub_database.get_user_portfolio_imports = lambda user_id: {}
        stub_database.get_virtual_positions = lambda user_id: []
        stub_database.get_virtual_transactions = lambda user_id: []
        stub_database.get_watchlist = lambda user_id: []

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch("ui.session.read_session_cookie", return_value=valid_token),
            patch("ui.session.flush_pending_cookie") as flush_cookie,
            patch.object(market_data.yf, "download", return_value=pd.DataFrame()),
        ):
            app = AppTest.from_file(
                str(Path(__file__).resolve().parents[1] / "dashboard.py")
            )
            app.run(timeout=30)

        self.assertFalse(app.exception, app.exception)
        stub_database.validate_user_session.assert_called_once_with(valid_token)
        stub_database.rotate_user_session.assert_called_once()
        flush_cookie.assert_called_once()
        self.assertEqual(app.session_state["user_id"], restored_user_id)
        self.assertEqual(app.session_state["_sa_session_token"], rotated_token)
        self.assertEqual(app.session_state["active_nav"], "Dashboard")

    def test_transient_db_error_does_not_logout_active_session(self):
        active_user_id = str(uuid.uuid4())
        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: "postgresql://test"
        stub_database.init_database = lambda: None
        stub_database.get_user_profile = Mock(side_effect=RuntimeError("temporary pool timeout"))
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
            app.session_state["user_id"] = active_user_id
            app.session_state["authenticated"] = True
            app.session_state["username"] = "nitesh"
            app.session_state["full_name"] = "Nitesh"
            app.run(timeout=30)

        self.assertFalse(app.exception, app.exception)
        self.assertEqual(app.session_state["user_id"], active_user_id)
        self.assertTrue(any("you remain signed in" in w.value for w in app.warning))

    def test_rate_limited_login_blocks_authentication(self):
        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: "postgresql://test"
        stub_database.init_database = lambda: None
        stub_database.is_auth_rate_limited = Mock(return_value=True)
        stub_database.authenticate_user = Mock(return_value=None)
        stub_database.record_auth_attempt = Mock()

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch("ui.session.read_session_cookie", return_value=None),
        ):
            app = AppTest.from_file(
                str(Path(__file__).resolve().parents[1] / "dashboard.py")
            )
            app.run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            app.text_input(key="auth_sign_in_username").set_value("nitesh")
            app.text_input(key="auth_sign_in_password").set_value("WrongPassword123")
            app.button(key="FormSubmitter:auth_sign_in_form-Unlock Dashboard →").click().run(timeout=30)

        self.assertFalse(app.exception, app.exception)
        stub_database.is_auth_rate_limited.assert_called_once()
        stub_database.authenticate_user.assert_not_called()
        self.assertTrue(any("Too many failed sign-in attempts" in err.value for err in app.error))

    def test_profile_menu_opens_settings_and_logout_dialog_revokes_session(self):
        uid = str(uuid.uuid4())
        tok = "C" * 43
        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: "postgresql://test"
        stub_database.init_database = lambda: None
        stub_database.get_user_profile = lambda user_id: {
            "username": "nitesh",
            "full_name": "Nitesh",
            "risk_profile": "MODERATE",
            "role": "USER",
            "created_at": pd.Timestamp("2026-12-01T00:00:00Z"),
            "last_login_at": pd.Timestamp("2026-12-24T00:00:00Z"),
        }
        stub_database.get_user_portfolio_imports = lambda user_id: {}
        stub_database.get_virtual_positions = lambda user_id: []
        stub_database.get_virtual_transactions = lambda user_id: []
        stub_database.get_watchlist = lambda user_id: []
        stub_database.revoke_user_session = Mock(return_value=True)

        with (
            patch.dict(sys.modules, {"database": stub_database}),
            patch("ui.session.read_session_cookie", return_value=tok),
            patch("ui.session.flush_pending_cookie"),
            patch.object(market_data.yf, "download", return_value=pd.DataFrame()),
        ):
            app = AppTest.from_file(
                str(Path(__file__).resolve().parents[1] / "dashboard.py")
            )
            app.session_state["user_id"] = uid
            app.session_state["_sa_session_token"] = tok
            app.session_state["active_nav"] = "Dashboard"
            app.run(timeout=30)

            self.assertFalse(app.exception, app.exception)
            self.assertTrue(any(b.key == "topbar_menu_profile" for b in app.button))
            self.assertTrue(any(b.key == "topbar_menu_settings" for b in app.button))
            self.assertTrue(any(b.key == "topbar_menu_logout" for b in app.button))

            # Navigate to Settings via profile menu
            app.button(key="topbar_menu_settings").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            self.assertEqual(app.session_state["active_nav"], "Settings")

            # Open logout confirmation dialog and confirm logout
            app.button(key="topbar_menu_logout").click().run(timeout=30)
            self.assertFalse(app.exception, app.exception)
            app.button(key="logout_dlg_confirm").click().run(timeout=30)

        self.assertFalse(app.exception, app.exception)
        stub_database.revoke_user_session.assert_called_once_with(tok)
        self.assertNotIn("user_id", app.session_state)

    def test_virtual_portfolio_fails_closed_when_database_missing(self):
        import ui.virtual_portfolio as vp

        stub_database = types.ModuleType("database")
        stub_database.database_url = lambda: ""

        def _script():
            import streamlit as st
            from ui.virtual_portfolio import render_virtual_portfolio
            render_virtual_portfolio(st.session_state["_db"])

        app = AppTest.from_function(_script)
        app.session_state["_db"] = stub_database
        app.session_state["user_id"] = str(uuid.uuid4())
        app.run(timeout=30)

        self.assertFalse(app.exception, app.exception)
        self.assertTrue(any("requires a connected PostgreSQL database" in e.value for e in app.error))
        self.assertNotIn("virtual_transactions", app.session_state)
        self.assertFalse(hasattr(vp, "_positions_from_local_transactions"))


if __name__ == "__main__":
    unittest.main()
