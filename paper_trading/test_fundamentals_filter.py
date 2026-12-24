import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fundamentals_filter import load_pass_symbols, apply_fundamental_gate


class FundamentalsFilterTests(unittest.TestCase):
    def _csv(self, folder):
        path = Path(folder) / "fundamentals.csv"
        pd.DataFrame([
            {"NSE symbol": "ABC", "fundamental_screen_status": "PASS", "data_as_of": "2026-12-23"},
            {"NSE symbol": "XYZ", "fundamental_screen_status": "FAIL", "data_as_of": "2026-12-23"},
            {"NSE symbol": "PQR", "fundamental_screen_status": "DATA_INCOMPLETE", "data_as_of": "2026-12-23"},
        ]).to_csv(path, index=False)
        return path

    def test_only_pass_symbols_are_allowed(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(load_pass_symbols(self._csv(folder), "2026-12-24"), {"ABC"})

    def test_future_snapshot_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "newer than the signal date"):
                load_pass_symbols(self._csv(folder), "2026-12-22")

    def test_stale_snapshot_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "stale"):
                load_pass_symbols(self._csv(folder), "2027-06-01")

    def test_gate_removes_non_pass_buys_but_keeps_other_signals(self):
        frame = pd.DataFrame([
            {"symbol": "ABC", "signal": "BUY"},
            {"symbol": "XYZ", "signal": "BUY"},
            {"symbol": "PQR", "signal": "HOLD"},
        ])
        result, total, passed = apply_fundamental_gate(frame, {"ABC"})
        self.assertEqual(total, 2)
        self.assertEqual(passed, 1)
        self.assertEqual(list(result["symbol"]), ["ABC", "PQR"])

    def test_committed_mcapital_snapshot_contains_all_82_pass_symbols(self):
        path = Path(__file__).resolve().parent / "fundamental_pass_candidates_2026-12-23.csv"
        symbols = load_pass_symbols(path, "2026-12-24")
        self.assertEqual(len(symbols), 82)


if __name__ == "__main__":
    unittest.main(verbosity=2)
