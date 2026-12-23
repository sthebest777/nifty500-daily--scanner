import unittest
import pandas as pd

from stock_selection.engine import rsi_value, make_technical_row


class EngineIndicatorTests(unittest.TestCase):
    def test_rsi_is_bounded(self):
        values = pd.Series([100 + i for i in range(20)], dtype=float)
        value = rsi_value(values)
        self.assertIsNotNone(value)
        self.assertGreaterEqual(value, 0)
        self.assertLessEqual(value, 100)

    def test_technical_row_calculates_required_market_fields(self):
        dates = pd.date_range("2026-01-01", periods=60, freq="B")
        close = [100 + i * 0.5 for i in range(60)]
        frame = pd.DataFrame({
            "date": dates,
            "open": [x - 0.2 for x in close],
            "high": [x + 1 for x in close],
            "low": [x - 1 for x in close],
            "close": close,
            "volume": [100000 + i * 100 for i in range(60)],
            "turnover": [x * (100000 + i * 100) for i, x in enumerate(close)],
        })
        row = make_technical_row(frame, benchmark_return=2.0)
        self.assertIsNotNone(row)
        for field in ("sma10", "sma21", "relative_strength_pct", "volume_ratio",
                      "rsi", "atr_pct", "avg_daily_turnover", "abnormal_gap"):
            self.assertIn(field, row)
            self.assertIsNotNone(row[field])

    def test_short_history_is_rejected(self):
        frame = pd.DataFrame({"date": pd.date_range("2026-01-01", periods=10, freq="B")})
        self.assertIsNone(make_technical_row(frame, benchmark_return=0.0))


if __name__ == "__main__":
    unittest.main()
