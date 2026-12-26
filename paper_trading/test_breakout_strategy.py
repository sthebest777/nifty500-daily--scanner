import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import breakout_strategy as strategy


class BreakoutStrategyTests(unittest.TestCase):
    def test_position_size_respects_point_seventy_five_percent_risk(self):
        qty = strategy.calculate_position_size(500, 470)
        self.assertEqual(qty, 25)
        self.assertLessEqual(qty * 30, 750)

    def test_position_size_respects_twenty_percent_allocation(self):
        qty = strategy.calculate_position_size(100, 95)
        self.assertLessEqual(qty * 100, 20000)

    def test_invalid_stop_returns_zero(self):
        self.assertEqual(strategy.calculate_position_size(100, 100), 0)
        self.assertEqual(strategy.calculate_position_size(100, 105), 0)

    def test_gap_above_three_percent_is_rejected(self):
        accepted, reason = strategy.validate_next_session_entry(500, 520, 470)
        self.assertFalse(accepted)
        self.assertIn("gap exceeds 3%", reason)

    def test_stop_wider_than_seven_percent_is_rejected(self):
        accepted, reason = strategy.validate_next_session_entry(500, 500, 460)
        self.assertFalse(accepted)
        self.assertIn("exceeds 7%", reason)

    def test_valid_next_session_entry_is_accepted(self):
        accepted, _ = strategy.validate_next_session_entry(500, 505, 470)
        self.assertTrue(accepted)

    def test_fundamentals_are_not_assumed_when_missing(self):
        score, available = strategy.fundamental_score(None)
        self.assertEqual(score, 0)
        self.assertFalse(available)

    def test_fundamental_score_checks_all_six_conditions(self):
        data = {
            "sales_growth_yoy": 12,
            "profit_growth_yoy": 20,
            "roe": 18,
            "roce": 19,
            "debt_equity": 0.2,
            "operating_cash_flow_positive": True,
        }
        score, available = strategy.fundamental_score(data)
        self.assertEqual(score, 15)
        self.assertTrue(available)

    def test_indicators_use_previous_twenty_sessions_for_breakout(self):
        import pandas as pd
        rows = []
        for i in range(220):
            close = 100 + i * 0.2
            rows.append({
                "date": pd.Timestamp("2025-01-01") + pd.Timedelta(days=i),
                "open": close - 0.1,
                "high": close + 0.5,
                "low": close - 0.5,
                "close": close,
                "volume": 100000,
            })
        df = strategy.add_indicators(pd.DataFrame(rows))
        self.assertEqual(df.iloc[-1]["prior_high20"], df.iloc[-2]["high"] if False else df.iloc[-21:-1]["high"].max())




if __name__ == "__main__":
    unittest.main(verbosity=2)
