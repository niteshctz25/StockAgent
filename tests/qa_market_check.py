import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
import yfinance as yf

from market_data import _filter_universe, analyse_symbols, market_index_quotes


class MarketHelperTests(unittest.TestCase):
    def test_search_filters_before_applying_scan_limit(self):
        universe = [f"SYMBOL{i:04d}" for i in range(250)] + ["RELIANCE"]

        self.assertEqual(
            _filter_universe(universe, " reliance ", 200),
            ["RELIANCE"],
        )
        self.assertEqual(len(_filter_universe(universe, "", 200)), 200)

    def test_analysis_returns_rows_for_multi_symbol_history(self):
        dates = pd.date_range("2025-01-01", periods=260, freq="D")
        closes = {
            "RELIANCE.NS": np.linspace(80.0, 120.0, len(dates)),
            "TCS.NS": np.linspace(160.0, 110.0, len(dates)),
        }
        columns = pd.MultiIndex.from_product(
            [closes.keys(), ["Close"]],
            names=["Ticker", "Price"],
        )
        history = pd.DataFrame(
            np.column_stack(list(closes.values())),
            index=dates,
            columns=columns,
        )

        with patch.object(yf, "download", return_value=history) as download:
            result = analyse_symbols(("RELIANCE", "TCS"))

        self.assertEqual(set(result["symbol"]), {"RELIANCE", "TCS"})
        self.assertTrue(np.isfinite(result["price"]).all())
        self.assertTrue(np.isfinite(result["return_1y_pct"]).all())
        download.assert_called_once()

    def test_analysis_supports_flat_single_symbol_history(self):
        dates = pd.date_range("2025-01-01", periods=260, freq="D")
        history = pd.DataFrame(
            {
                "Close": np.linspace(80.0, 120.0, len(dates)),
                "Volume": np.full(len(dates), 1000),
            },
            index=dates,
        )

        with patch.object(yf, "download", return_value=history):
            result = analyse_symbols(("RELIANCE",))

        self.assertEqual(result["symbol"].tolist(), ["RELIANCE"])
        self.assertAlmostEqual(result.iloc[0]["price"], 120.0)

    def test_analysis_skips_market_download_for_empty_query(self):
        with patch.object(yf, "download") as download:
            result = analyse_symbols(())

        self.assertTrue(result.empty)
        download.assert_not_called()

    def test_market_index_quotes_return_prices_and_daily_changes(self):
        tickers = ["^NSEI", "^BSESN", "^NSEBANK"]
        dates = pd.date_range("2025-01-01", periods=2, freq="D")
        closes = {
            "^NSEI": [100.0, 102.0],
            "^BSESN": [200.0, 198.0],
            "^NSEBANK": [300.0, 300.0],
        }
        columns = pd.MultiIndex.from_product(
            [tickers, ["Close"]],
            names=["Ticker", "Price"],
        )
        history = pd.DataFrame(
            np.column_stack([closes[ticker] for ticker in tickers]),
            index=dates,
            columns=columns,
        )

        with patch.object(yf, "download", return_value=history) as download:
            result = market_index_quotes()

        self.assertEqual(result["NIFTY 50"]["price"], 102.0)
        self.assertAlmostEqual(result["NIFTY 50"]["change_pct"], 2.0)
        self.assertAlmostEqual(result["SENSEX"]["change_pct"], -1.0)
        self.assertEqual(result["NIFTY BANK"]["change_pct"], 0.0)
        download.assert_called_once()

    def test_market_index_quotes_do_not_reuse_unlabelled_or_invalid_prices(self):
        dates = pd.date_range("2025-01-01", periods=2, freq="D")
        ambiguous_flat_history = pd.DataFrame(
            {"Close": [100.0, 101.0]},
            index=dates,
        )
        with patch.object(yf, "download", return_value=ambiguous_flat_history):
            self.assertEqual(market_index_quotes(), {})

        invalid_history = pd.DataFrame(
            {"Open": [100.0, 101.0]},
            index=dates,
        )
        with patch.object(yf, "download", return_value=invalid_history):
            self.assertEqual(market_index_quotes(), {})

    def test_flat_price_history_reports_neutral_rsi(self):
        dates = pd.date_range("2025-01-01", periods=260, freq="D")
        history = pd.DataFrame(
            {
                "Close": np.full(len(dates), 100.0),
                "Volume": np.full(len(dates), 1000.0),
            },
            index=dates,
        )
        with patch.object(yf, "download", return_value=history):
            result = analyse_symbols(("FLATCO",))

        self.assertEqual(result.iloc[0]["rsi"], 50.0)

    def test_enrich_stock_recommendations_scales_upside_with_factor_strength(self):
        from market_data import enrich_stock_recommendations

        df = pd.DataFrame([
            {
                "symbol": "STRONGCO",
                "price": 100.0,
                "ma20": 95.0,
                "ma50": 90.0,
                "ma200": 80.0,
                "rsi": 58.0,
                "macd": 2.0,
                "macd_signal": 1.0,
                "volatility_pct": 20.0,
                "bollinger_width": 0.08,
                "volume_ratio": 1.5,
                "return_1m_pct": 8.0,
                "return_3m_pct": 14.0,
                "return_6m_pct": 25.0,
                "return_1y_pct": 35.0,
                "atr": 2.5,
                "score": 30,
            },
            {
                "symbol": "WEAKCO",
                "price": 100.0,
                "ma20": 105.0,
                "ma50": 110.0,
                "ma200": 120.0,
                "rsi": 35.0,
                "macd": -2.0,
                "macd_signal": -1.0,
                "volatility_pct": 40.0,
                "bollinger_width": 0.25,
                "volume_ratio": 0.7,
                "return_1m_pct": -5.0,
                "return_3m_pct": -8.0,
                "return_6m_pct": -15.0,
                "return_1y_pct": -20.0,
                "atr": 2.5,
                "score": 0,
            },
        ])
        enriched = enrich_stock_recommendations(df)
        strong = enriched.loc[enriched["symbol"] == "STRONGCO"].iloc[0]
        weak = enriched.loc[enriched["symbol"] == "WEAKCO"].iloc[0]

        self.assertEqual(strong["rank"], 1)
        self.assertGreater(strong["confidence_pct"], weak["confidence_pct"])
        self.assertGreater(strong["expected_upside_pct"], weak["expected_upside_pct"])
        self.assertGreater(strong["target_price"], strong["price"])
        self.assertLess(strong["stop_loss"], strong["price"])
        self.assertIn("30–60 days", strong["hold_days"])
        self.assertEqual(weak["signal"], "Avoid")
        self.assertTrue(strong["why_choose"])

    def test_match_direct_growth_scheme_excludes_regular_and_idcw(self):
        from market_data import match_direct_growth_scheme

        schemes = pd.DataFrame([
            {"code": "1", "name": "Parag Parikh Flexi Cap Fund - Regular Plan - Growth"},
            {"code": "2", "name": "Parag Parikh Flexi Cap Fund - Direct Plan - IDCW"},
            {"code": "3", "name": "Parag Parikh Flexi Cap Fund - Direct Plan - Growth"},
        ])
        matched = match_direct_growth_scheme(schemes, "Parag Parikh Flexi Cap Fund")
        self.assertEqual(matched, ("3", "Parag Parikh Flexi Cap Fund - Direct Plan - Growth"))

    def test_rank_top_mutual_funds_computes_metrics_and_caps_at_ten(self):
        from market_data import rank_top_mutual_funds

        schemes = pd.DataFrame([
            {"code": "101", "name": "Parag Parikh Flexi Cap Fund - Direct Plan - Growth"},
            {"code": "102", "name": "HDFC Flexi Cap Fund - Direct Plan - Growth"},
        ])
        dates = pd.date_range("2023-01-01", periods=1100, freq="D")

        def _fake_nav(code):
            growth = 1.6 if code == "101" else 1.25
            return (
                pd.DataFrame({"date": dates, "nav": np.linspace(100.0, 100.0 * growth, len(dates))}),
                f"Fund {code}",
            )

        ranked = rank_top_mutual_funds(schemes, _fake_nav)
        self.assertEqual(len(ranked), 2)
        self.assertEqual(ranked.iloc[0]["Code"], "101")
        self.assertGreater(ranked.iloc[0]["Confidence %"], ranked.iloc[1]["Confidence %"])
        self.assertGreater(ranked.iloc[0]["Target 1Y (₹)"], ranked.iloc[0]["NAV (₹)"])
        self.assertLess(ranked.iloc[0]["Review Stop (₹)"], ranked.iloc[0]["NAV (₹)"])

    def test_sector_index_performance_returns_ranked_sectors(self):
        from market_data import sector_index_performance

        dates = pd.date_range("2026-01-01", periods=70, freq="D")
        cols = pd.MultiIndex.from_product([["^NSEBANK", "^CNXIT"], ["Close"]], names=["Ticker", "Price"])
        frame = pd.DataFrame(
            np.column_stack([np.linspace(100.0, 115.0, len(dates)), np.linspace(100.0, 92.0, len(dates))]),
            index=dates,
            columns=cols,
        )
        with patch.object(yf, "download", return_value=frame):
            sectors = sector_index_performance()

        self.assertEqual(sectors.iloc[0]["Sector"], "NIFTY Bank")
        self.assertEqual(sectors.iloc[0]["Trend"], "Bullish")
        self.assertEqual(sectors.iloc[1]["Trend"], "Bearish")

    def test_sector_top_5_baskets_cover_12_sectors_with_5_stocks_each(self):
        from market_data import SECTOR_BASKETS, SECTOR_TOP_5_BASKETS

        expected = {
            "Energy & Power", "PSU", "Defence", "Banking & Financial Services",
            "IT & Technology", "Infrastructure", "Railway", "Automobile & EV",
            "Healthcare & Pharmaceuticals", "FMCG", "Metal & Mining", "Renewable Energy",
        }
        self.assertEqual(set(SECTOR_TOP_5_BASKETS.keys()), expected)
        self.assertEqual(set(SECTOR_BASKETS.keys()), expected)
        for name, meta in SECTOR_TOP_5_BASKETS.items():
            self.assertEqual(len(meta["stocks"]), 5, f"{name} Top 5 should have 5 stocks")
        for name, meta in SECTOR_BASKETS.items():
            self.assertEqual(len(meta["stocks"]), 10, f"{name} should have 10 stocks")
            symbols = [sym for sym, _, _ in meta["stocks"]]
            self.assertEqual(len(symbols), len(set(symbols)), f"{name} has duplicate symbols")

    def test_format_market_cap_inr_formats_crores_and_lakh_crores(self):
        from market_data import format_market_cap_inr

        self.assertEqual(format_market_cap_inr(None), "N/A")
        self.assertEqual(format_market_cap_inr(-5), "N/A")
        self.assertEqual(format_market_cap_inr(9_094_786_417_332), "₹9.09 L Cr")
        self.assertEqual(format_market_cap_inr(250_000_000_000), "₹25,000 Cr")

    def test_rank_top_mutual_funds_tags_broad_category_and_risk(self):
        from market_data import rank_top_mutual_funds

        schemes = pd.DataFrame([
            {"code": "201", "name": "HDFC Corporate Bond Fund - Direct Plan - Growth"},
            {"code": "202", "name": "HDFC Balanced Advantage Fund - Direct Plan - Growth"},
        ])
        dates = pd.date_range("2023-01-01", periods=1100, freq="D")

        def _fake_nav(code):
            growth = 1.24 if code == "201" else 1.45
            return (
                pd.DataFrame({"date": dates, "nav": np.linspace(100.0, 100.0 * growth, len(dates))}),
                f"Fund {code}",
            )

        ranked = rank_top_mutual_funds(schemes, _fake_nav)
        self.assertEqual(set(ranked["Broad Category"]), {"Debt", "Hybrid"})
        self.assertTrue((ranked["Expense Ratio"] == "Check AMC / Groww").all())
        debt_row = ranked.loc[ranked["Code"] == "201"].iloc[0]
        self.assertIn(debt_row["Risk"], {"Low", "Moderate"})

    def test_latest_prices_by_exchange_supports_nse_bse_and_daily_fallback(self):
        from market_data import latest_prices_by_exchange

        dates = pd.date_range("2026-12-18", periods=2, freq="D")

        def _fake_download(tickers, period, interval, **kwargs):
            if tickers == ["TCS.NS"] and interval == "5m":
                return pd.DataFrame({"Close": [3450.0, 3510.25]}, index=dates)
            if tickers == ["RELIANCE.BO"] and interval == "5m":
                return pd.DataFrame()  # force daily fallback
            if tickers == ["RELIANCE.BO"] and interval == "1d":
                return pd.DataFrame({"Close": [2880.0, 2912.5]}, index=dates)
            return pd.DataFrame()

        with patch.object(yf, "download", side_effect=_fake_download):
            prices = latest_prices_by_exchange([("tcs", "NSE"), ("RELIANCE", "BSE")])

        self.assertEqual(prices, {("TCS", "NSE"): 3510.25, ("RELIANCE", "BSE"): 2912.5})


if __name__ == "__main__":
    unittest.main()
