import tempfile
import unittest
from pathlib import Path
import pandas as pd

from data_quality_audit import audit_file


class DataQualityAuditTests(unittest.TestCase):
    def test_clean_rows_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "CLEAN.csv"
            pd.DataFrame([
                ["2024-01-01", 100, 105, 99, 103, 1000],
                ["2024-01-02", 103, 106, 102, 104, 1100],
            ], columns=["date", "open", "high", "low", "close", "volume"]).to_csv(p, index=False)
            summary, flagged = audit_file(p)
            self.assertEqual(summary["status"], "PASS")
            self.assertTrue(flagged.empty)

    def test_extreme_return_flagged_not_adjusted(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "SPLIT.csv"
            pd.DataFrame([
                ["2024-01-01", 100, 102, 99, 100, 1000],
                ["2024-01-02", 50, 51, 49, 50, 2000],
            ], columns=["date", "open", "high", "low", "close", "volume"]).to_csv(p, index=False)
            summary, flagged = audit_file(p)
            self.assertEqual(summary["status"], "REVIEW_REQUIRED")
            self.assertIn("extreme_close_return_review_corporate_action_or_data", summary["issues"])
            self.assertEqual(float(flagged.iloc[0]["close"]), 50.0)

    def test_invalid_ohlc_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "BAD.csv"
            pd.DataFrame([
                ["2024-01-01", 100, 90, 95, 98, 1000],
            ], columns=["date", "open", "high", "low", "close", "volume"]).to_csv(p, index=False)
            summary, _ = audit_file(p)
            self.assertEqual(summary["status"], "REVIEW_REQUIRED")
            self.assertIn("high_below_ohlc", summary["issues"])


if __name__ == "__main__":
    unittest.main()
