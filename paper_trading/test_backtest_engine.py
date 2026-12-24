import sys
import unittest
import pandas as pd
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backtest_engine as engine


class BacktestEngineTests(unittest.TestCase):
    def test_metrics_calculate_win_rate_and_drawdown(self):
        trades = [
            {"pnl": 100.0},
            {"pnl": -50.0},
            {"pnl": 50.0},
        ]
        curve = [
            {"equity": 100000.0},
            {"equity": 100100.0},
            {"equity": 99900.0},
        ]
        metrics = engine.calculate_metrics(trades, curve, 100000.0)
        self.assertEqual(metrics["total_trades"], 3)
        self.assertEqual(metrics["win_rate_pct"], 66.67)
        self.assertEqual(metrics["profit_factor"], 3.0)
        self.assertAlmostEqual(metrics["max_drawdown_pct"], 0.2, places=2)

    def test_missing_ohlcv_file_is_rejected(self):
        with self.assertRaises(ValueError):
            engine.run_backtest("this_folder_should_not_exist", "missing_benchmark.csv")


    def test_end_of_data_uses_last_bar_not_after_benchmark_end(self):
        frame = pd.DataFrame({
            "date": pd.to_datetime(["2025-12-30", "2026-01-05"]),
            "close": [100.0, 150.0],
        }).set_index("date", drop=False)
        bar = engine._last_bar_on_or_before(frame, pd.Timestamp("2025-12-31"))
        self.assertEqual(float(bar["close"]), 100.0)
        self.assertEqual(pd.Timestamp(bar["date"]), pd.Timestamp("2025-12-30"))

    def test_end_of_data_returns_none_when_no_prior_bar(self):
        frame = pd.DataFrame({
            "date": pd.to_datetime(["2026-01-05"]),
            "close": [150.0],
        }).set_index("date", drop=False)
        self.assertIsNone(engine._last_bar_on_or_before(frame, pd.Timestamp("2025-12-31")))


if __name__ == "__main__":
    unittest.main(verbosity=2)

# Backtest engine test workflow trigger.
