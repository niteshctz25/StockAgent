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


if __name__ == "__main__":
    unittest.main()
