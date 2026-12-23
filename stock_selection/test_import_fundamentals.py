import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from stock_selection.import_fundamentals import normalise, FIELDS


class FundamentalsImportTests(unittest.TestCase):
    def test_maps_common_export_aliases(self):
        row = {
            "NSE Symbol": "RELIANCE", "Company": "Reliance Industries",
            "Revenue Growth Quarter YoY (%)": "12.5%",
            "Net Profit Growth Quarter YoY (%)": "18%",
            "ROE": "14", "ROCE": "19", "Debt / Equity": "0.2",
            "Operating Cash Flow Positive": "true",
        }
        result = normalise(row, "MCapital export")
        self.assertEqual(result["symbol"], "RELIANCE")
        self.assertEqual(result["sales_growth_yoy_pct"], "12.5")
        self.assertEqual(result["profit_growth_yoy_pct"], "18")
        self.assertEqual(result["operating_cash_flow_positive"], "yes")
        self.assertEqual(set(result), set(FIELDS))

    def test_missing_values_stay_blank(self):
        result = normalise({"NSE Symbol": "ABC"}, "Test source")
        self.assertEqual(result["roe_pct"], "")
        self.assertEqual(result["operating_cash_flow_positive"], "")

    def test_rejects_non_numeric_metric(self):
        with self.assertRaises(ValueError):
            normalise({"symbol": "ABC", "ROE": "unknown"}, "Test source")

    def test_rejects_invalid_cashflow_flag(self):
        with self.assertRaises(ValueError):
            normalise({"symbol": "ABC", "Operating Cash Flow Positive": "maybe"}, "Test source")


if __name__ == "__main__":
    unittest.main()
