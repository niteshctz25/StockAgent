import ast
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
import yfinance as yf


class _CacheDecorator:
    def cache_data(self, *args, **kwargs):
        return lambda function: function


def _load_market_helpers():
    dashboard = Path(__file__).with_name("dashboard.py")
    tree = ast.parse(dashboard.read_text(encoding="utf-8"))
    names = {"close_series", "_filter_universe", "analyse"}
    functions = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    found = {node.name for node in functions}
    if found != names:
        raise RuntimeError(f"Missing market helpers: {sorted(names - found)}")

    namespace = {
        "np": np,
        "pd": pd,
        "st": _CacheDecorator(),
        "yf": yf,
    }
    exec(
        compile(ast.Module(body=functions, type_ignores=[]), str(dashboard), "exec"),
        namespace,
    )
    return namespace


class MarketHelperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.helpers = _load_market_helpers()

    def test_search_filters_before_applying_scan_limit(self):
        universe = [f"SYMBOL{i:04d}" for i in range(250)] + ["RELIANCE"]

        self.assertEqual(
            self.helpers["_filter_universe"](universe, " reliance ", 200),
            ["RELIANCE"],
        )
        self.assertEqual(len(self.helpers["_filter_universe"](universe, "", 200)), 200)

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
            result = self.helpers["analyse"](("RELIANCE", "TCS"))

        self.assertEqual(set(result["symbol"]), {"RELIANCE", "TCS"})
        self.assertTrue(np.isfinite(result["price"]).all())
        download.assert_called_once()

    def test_analysis_skips_market_download_for_empty_query(self):
        with patch.object(yf, "download") as download:
            result = self.helpers["analyse"](())

        self.assertTrue(result.empty)
        download.assert_not_called()


if __name__ == "__main__":
    unittest.main()
