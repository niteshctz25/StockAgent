import io
import json
import os
import sys
import types
import unittest
from unittest.mock import Mock, patch

import pandas as pd

from portfolio_data import (
    ai_market_instrument,
    parse_groww_export,
    portfolio_totals,
    refresh_holding_prices,
    validate_recommendations,
)

_psycopg_stub = types.ModuleType("psycopg")
_psycopg_stub.errors = types.SimpleNamespace(
    UniqueViolation=type("UniqueViolation", (Exception,), {})
)
sys.modules["psycopg"] = _psycopg_stub
_psycopg_pool_stub = types.ModuleType("psycopg_pool")
_psycopg_pool_stub.ConnectionPool = type("ConnectionPool", (), {})
sys.modules["psycopg_pool"] = _psycopg_pool_stub

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
from portfolio_refresh import _gemini_recommendations
import portfolio_refresh


def _xlsx_bytes(rows, sheet_name):
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame(rows).to_excel(
            writer, sheet_name=sheet_name, header=False, index=False
        )
    return buffer.getvalue()


class PortfolioImportTests(unittest.TestCase):
    def test_stock_statement_with_title_rows_and_isin_mapping(self):
        workbook = _xlsx_bytes(
            [
                ["Groww Stocks Holdings Statement"],
                ["As on 12-12-2026"],
                [
                    "Stock Name", "ISIN", "Quantity", "Average buy price",
                    "Buy value", "Closing price", "Closing value",
                ],
                ["Example Industries", "INE123A01016", 10, 100, 1000, 120, 1200],
                ["Total", None, None, None, None, None, None],
            ],
            "Holdings",
        )
        master = pd.DataFrame(
            [{
                "symbol": "EXAMPLE",
                "name": "Example Industries",
                "isin": "INE123A01016",
            }]
        )

        parsed = parse_groww_export(workbook, "stocks.xlsx", master)

        self.assertEqual(parsed["asset_type"], "STOCK")
        self.assertEqual(parsed["holdings"][0]["symbol"], "EXAMPLE")
        self.assertEqual(parsed["source_as_of"], "2026-12-12")
        self.assertEqual(parsed["holdings"][0]["current_value"], 1200)
        self.assertEqual(parsed["holdings"][0]["pnl"], 200)

    def test_mutual_fund_statement_and_combined_totals(self):
        workbook = _xlsx_bytes(
            [
                ["Groww Mutual Fund Report"],
                ["As on 2026-12-13"],
                ["Scheme Name", "Units", "Invested Value", "Current Value"],
                ["Example Equity Fund Direct Growth", 2.5, 1000, 1100],
            ],
            "Mutual Funds",
        )

        parsed = parse_groww_export(workbook, "funds.xlsx")

        self.assertEqual(parsed["asset_type"], "MUTUAL_FUND")
        self.assertEqual(parsed["source_as_of"], "2026-12-13")
        self.assertAlmostEqual(parsed["holdings"][0]["quantity"], 2.5)
        self.assertEqual(parsed["holdings"][0]["current_price"], 440)
        self.assertEqual(parsed["holdings"][0]["pnl"], 100)
        totals = portfolio_totals(parsed["holdings"])
        self.assertEqual(totals["invested"], 1000)
        self.assertEqual(totals["current_value"], 1100)

    def test_refresh_updates_quotes_without_changing_uploaded_cost_basis(self):
        holding = {
            "symbol": "EXAMPLE",
            "name": "Example Industries",
            "asset_type": "STOCK",
            "quantity": 10,
            "avg_price": 100,
            "invested": 1000,
            "current_price": 110,
            "current_value": 1100,
            "pnl": 100,
            "quote_status": "statement",
        }

        refreshed = refresh_holding_prices([holding], {"EXAMPLE": 125}, {})

        self.assertEqual(refreshed[0]["invested"], 1000)
        self.assertEqual(refreshed[0]["current_value"], 1250)
        self.assertEqual(refreshed[0]["pnl"], 250)
        self.assertEqual(refreshed[0]["quote_status"], "refreshed")

    def test_ai_payload_and_targets_exclude_position_details(self):
        instrument = ai_market_instrument(
            symbol="EXAMPLE",
            name="Example Industries",
            asset_type="STOCK",
            current_price=125,
            indicators={
                "price": 125,
                "rsi": 55,
                "return_1y_pct": 12,
                "quantity": 10,
                "invested": 1000,
                "current_value": 1250,
                "pnl": 250,
            },
        )
        result = validate_recommendations(
            {
                "recommendations": [
                    {
                        "symbol": "EXAMPLE",
                        "recommendation": "HOLD",
                        "confidence_score": 65,
                        "rationale": "Indicators are mixed.",
                        "target_1m": 130,
                        "target_2m": 132,
                        "target_3m": 135,
                        "target_6m": 140,
                        "target_1y": 150,
                    }
                ]
            },
            {"EXAMPLE"},
        )

        self.assertEqual(instrument["indicators"]["return_1y_pct"], 12)
        self.assertNotIn("quantity", instrument["indicators"])
        self.assertNotIn("invested", instrument["indicators"])
        self.assertNotIn("pnl", instrument["indicators"])
        self.assertEqual(result[0]["target_1y"], 150)

    def test_ai_rejects_recommendations_for_unknown_instruments(self):
        with self.assertRaises(ValueError):
            validate_recommendations(
                {
                    "recommendations": [
                        {
                            "symbol": "OTHER",
                            "recommendation": "BUY",
                            "confidence_score": 70,
                        }
                    ]
                },
                {"EXAMPLE"},
            )

    def test_gemini_request_contains_only_whitelisted_market_context(self):
        instrument = ai_market_instrument(
            symbol="EXAMPLE",
            name="Example Industries",
            asset_type="STOCK",
            current_price=125,
            indicators={
                "price": 125,
                "rsi": 55,
                "return_1y_pct": 12,
                "quantity": 10,
                "invested": 1000,
                "current_value": 1250,
                "pnl": 250,
            },
        )
        response = Mock()
        response.ok = True
        response.json.return_value = {
            "candidates": [{
                "content": {
                    "parts": [{
                        "text": json.dumps({
                            "market_summary": "Mixed signals.",
                            "recommendations": [{
                                "symbol": "EXAMPLE",
                                "recommendation": "HOLD",
                                "confidence_score": 60,
                                "rationale": "Indicators are mixed.",
                            }],
                        })
                    }]
                }
            }]
        }

        with patch("portfolio_refresh.requests.post", return_value=response) as post:
            _gemini_recommendations("test-key", [instrument], None, "MORNING")

        prompt_text = post.call_args.kwargs["json"]["contents"][0]["parts"][0]["text"]
        self.assertNotIn('"quantity"', prompt_text)
        self.assertNotIn('"invested"', prompt_text)
        self.assertNotIn('"current_value"', prompt_text)
        self.assertNotIn('"pnl"', prompt_text)
        self.assertIn('"return_1y_pct"', prompt_text)

    def test_mutual_fund_nav_exposes_one_year_return(self):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "status": "SUCCESS",
            "data": [
                {"date": "01-01-2024", "nav": "100"},
                {"date": "01-01-2025", "nav": "120"},
            ],
        }

        with patch("portfolio_refresh.requests.get", return_value=response):
            nav, metrics = portfolio_refresh._mutual_fund_nav("12345")

        self.assertEqual(nav, 120)
        self.assertAlmostEqual(metrics["return_1y_pct"], 20)

    def test_refresh_persists_fallback_prices_without_gemini(self):
        user_id = "6a34206d-70e8-455b-a5cc-b574108658c6"
        run_id = "201bf66e-6a42-4780-85d8-6c8c0aac3f98"
        snapshot_id = "301bf66e-6a42-4780-85d8-6c8c0aac3f98"
        holdings = [{
            "symbol": "TCS",
            "name": "TCS",
            "asset_type": "STOCK",
            "isin": "INE467B01029",
            "quantity": 2,
            "avg_price": 100,
            "invested": 200,
            "current_price": 110,
            "current_value": 220,
            "pnl": 20,
            "quote_status": "statement",
        }]
        master = pd.DataFrame([{
            "symbol": "TCS",
            "name": "Tata Consultancy Services",
            "series": "EQ",
            "isin": "INE467B01029",
        }])
        db = portfolio_refresh.database

        with (
            patch.dict("os.environ", {"GEMINI_API_KEY": ""}),
            patch.object(db, "get_user_portfolio_imports", return_value={
                "STOCK": {"holdings": holdings}
            }),
            patch.object(db, "start_refresh_run", return_value=run_id),
            patch.object(db, "update_user_portfolio_import") as update_import,
            patch.object(db, "save_portfolio_snapshot", return_value=snapshot_id),
            patch.object(db, "finish_refresh_run") as finish_run,
            patch.object(portfolio_refresh, "nse_security_master", return_value=master),
            patch.object(portfolio_refresh, "latest_stock_prices", return_value={"TCS": 120}),
        ):
            result = portfolio_refresh.refresh_user_portfolio(user_id, "MORNING")

        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(result["holdings"][0]["current_value"], 240)
        self.assertEqual(result["holdings"][0]["pnl"], 40)
        self.assertIsNone(result["report_id"])
        update_import.assert_called_once()
        finish_run.assert_called_once()
        self.assertEqual(finish_run.call_args.args[2], "PARTIAL")

    def test_gemini_failure_keeps_saved_market_refresh(self):
        user_id = "6a34206d-70e8-455b-a5cc-b574108658c6"
        run_id = "201bf66e-6a42-4780-85d8-6c8c0aac3f98"
        snapshot_id = "301bf66e-6a42-4780-85d8-6c8c0aac3f98"
        holdings = [{
            "symbol": "TCS",
            "name": "TCS",
            "asset_type": "STOCK",
            "isin": "INE467B01029",
            "quantity": 2,
            "avg_price": 100,
            "invested": 200,
            "current_price": 110,
            "current_value": 220,
            "pnl": 20,
            "quote_status": "statement",
        }]
        master = pd.DataFrame([{
            "symbol": "TCS",
            "name": "Tata Consultancy Services",
            "series": "EQ",
            "isin": "INE467B01029",
        }])
        analysis = pd.DataFrame([{
            "symbol": "TCS",
            "price": 120,
            "score": 18,
            "month_pct": 2,
            "six_month_pct": 5,
            "volatility_pct": 20,
            "rsi": 55,
        }])
        db = portfolio_refresh.database

        with (
            patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}),
            patch.object(db, "get_user_portfolio_imports", return_value={
                "STOCK": {"holdings": holdings}
            }),
            patch.object(db, "start_refresh_run", return_value=run_id),
            patch.object(db, "update_user_portfolio_import"),
            patch.object(db, "save_portfolio_snapshot", return_value=snapshot_id),
            patch.object(db, "finish_refresh_run") as finish_run,
            patch.object(db, "save_portfolio_ai_report") as save_report,
            patch.object(portfolio_refresh, "nse_security_master", return_value=master),
            patch.object(portfolio_refresh, "nse_stock_universe", return_value=["TCS"]),
            patch.object(portfolio_refresh, "analyse_symbols", return_value=analysis),
            patch.object(portfolio_refresh, "benchmark_metrics", return_value={}),
            patch.object(
                portfolio_refresh,
                "_gemini_recommendations",
                side_effect=portfolio_refresh.requests.RequestException,
            ),
        ):
            result = portfolio_refresh.refresh_user_portfolio(user_id, "MORNING")

        self.assertEqual(result["status"], "PARTIAL")
        self.assertIsNone(result["report_id"])
        self.assertTrue(result["holdings"])
        finish_run.assert_called_once()
        self.assertEqual(finish_run.call_args.args[2], "PARTIAL")
        save_report.assert_not_called()

    def test_stock_import_preserves_valid_symbol_without_security_master(self):
        workbook = _xlsx_bytes(
            [
                ["Stock Name", "Symbol", "Quantity", "Average buy price", "Closing price"],
                ["Example Industries", "EXAMPLE", 5, 100, "-"],
            ],
            "Holdings",
        )
        with self.assertRaisesRegex(ValueError, "Closing value or Closing price"):
            parse_groww_export(workbook, "stocks.xlsx", None)

        workbook_with_value = _xlsx_bytes(
            [
                ["Stock Name", "Symbol", "Quantity", "Average buy price", "Closing price", "Closing value"],
                ["Example Industries", "EXAMPLE", 5, 100, "-", 600],
            ],
            "Holdings",
        )
        parsed = parse_groww_export(workbook_with_value, "stocks.xlsx", None)
        self.assertEqual(parsed["holdings"][0]["symbol"], "EXAMPLE")
        self.assertEqual(parsed["holdings"][0]["current_price"], 120.0)

    def test_refresh_ignores_non_finite_stock_prices(self):
        holding = {
            "symbol": "EXAMPLE",
            "name": "Example Industries",
            "asset_type": "STOCK",
            "quantity": 10,
            "avg_price": 100,
            "invested": 1000,
            "current_price": 110,
            "current_value": 1100,
            "pnl": 100,
            "quote_status": "statement",
        }
        refreshed = refresh_holding_prices([holding], {"EXAMPLE": float("nan")}, {})
        self.assertEqual(refreshed[0]["quote_status"], "stale")
        self.assertEqual(refreshed[0]["current_value"], 1100)

    def test_stock_import_never_guesses_unrelated_symbol_from_name_words(self):
        master = pd.DataFrame([
            {"symbol": "RELIANCE", "name": "Reliance Industries Limited", "isin": "INE002A01018"},
            {"symbol": "RPOWER", "name": "Reliance Power Limited", "isin": "INE614G01033"},
            {"symbol": "OIL", "name": "Oil India Limited", "isin": "INE274J01014"},
            {"symbol": "GROWW", "name": "Billionbrains Garage Ventures Limited", "isin": "INE000X01010"},
        ])
        workbook = _xlsx_bytes(
            [
                ["Stock Name", "ISIN", "Quantity", "Average buy price", "Closing price", "Closing value"],
                ["Reliance Power Ltd", "INE614G01033", 100, 40, 30, 3000],
                ["Indian Oil Corporation Ltd", "INE242A01010", 50, 150, 140, 7000],
                ["Groww Nifty 50 ETF", "INF666M01010", 20, 250, 240, 4800],
            ],
            "Holdings",
        )
        parsed = parse_groww_export(workbook, "stocks.xlsx", master)
        by_name = {h["name"]: h["symbol"] for h in parsed["holdings"]}
        self.assertEqual(by_name["Reliance Power Ltd"], "RPOWER")
        self.assertIsNone(by_name["Indian Oil Corporation Ltd"])
        self.assertIsNone(by_name["Groww Nifty 50 ETF"])

    def test_refresh_heals_previously_corrupted_symbols_using_isin_and_name(self):
        master = pd.DataFrame([
            {"symbol": "RELIANCE", "name": "Reliance Industries Limited", "isin": "INE002A01018"},
            {"symbol": "RPOWER", "name": "Reliance Power Limited", "isin": "INE614G01033"},
            {"symbol": "GROWW", "name": "Billionbrains Garage Ventures Limited", "isin": "INE000X01010"},
        ])
        corrupted = [
            {"name": "Reliance Power Ltd", "symbol": "RELIANCE", "isin": "INE614G01033"},
            {"name": "Groww Nifty 50 ETF", "symbol": "GROWW", "isin": "INF666M01010"},
        ]
        healed = portfolio_refresh._map_imported_stock_symbols(corrupted, master)
        self.assertEqual(healed[0]["symbol"], "RPOWER")
        self.assertIsNone(healed[1]["symbol"])

    def test_mutual_fund_parser_skips_summary_rows(self):
        workbook = _xlsx_bytes(
            [
                ["Scheme Name", "Units", "Invested Value", "Current Value"],
                ["Example Equity Fund Direct Growth", 10, 1000, 900],
                ["Total", 10, 1000, 900],
                ["Grand Total", 10, 1000, 900],
            ],
            "Mutual Funds",
        )
        parsed = parse_groww_export(workbook, "funds.xlsx")
        self.assertEqual(len(parsed["holdings"]), 1)
        self.assertEqual(parsed["holdings"][0]["pnl"], -100)

    def test_mutual_fund_fuzzy_match_respects_plan_and_option_tags(self):
        schemes = pd.DataFrame([
            {"code": "101", "name": "HDFC Mid Cap Opportunities Fund - Regular Plan - Growth"},
            {"code": "102", "name": "HDFC Mid Cap Opportunities Fund - Direct Plan - IDCW"},
        ])
        matched = portfolio_refresh._resolve_fund_code(
            "HDFC Mid Cap Opportunities Fund - Direct Plan - Growth",
            schemes,
        )
        self.assertIsNone(matched)

    def test_upload_rejects_oversized_and_malformed_archives(self):
        import zipfile

        oversized = b"x" * (10 * 1024 * 1024 + 1)
        with self.assertRaisesRegex(ValueError, "10 MB"):
            parse_groww_export(oversized, "huge.xlsx")

        # Corrupted non-zip bytes pretending to be xlsx
        with self.assertRaisesRegex(ValueError, "corrupted or invalid"):
            parse_groww_export(b"not a zip archive", "bad.xlsx")

        # Zip archive exceeding safe entry count
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for idx in range(55):
                zf.writestr(f"xl/f{idx}.xml", "<x/>")
        with self.assertRaisesRegex(ValueError, "too many"):
            parse_groww_export(buf.getvalue(), "bomb.xlsx")

    def test_mutual_fund_nav_rejects_non_numeric_scheme_code(self):
        with patch("portfolio_refresh.requests.get") as get_fn:
            with self.assertRaisesRegex(ValueError, "scheme code"):
                portfolio_refresh._mutual_fund_nav("123/../../evil")
        get_fn.assert_not_called()


if __name__ == "__main__":
    unittest.main()
