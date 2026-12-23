import unittest

from stock_selection.risk_scoring import calculate_risk_score


class RiskScoreTests(unittest.TestCase):
    def test_good_quality_metrics_score_full_marks(self):
        row = {
            "atr_pct": "2.5",
            "avg_daily_turnover": "60000000",
            "abnormal_gap": "no",
        }
        self.assertEqual(calculate_risk_score(row), 15)

    def test_high_volatility_low_liquidity_and_gap_score_zero(self):
        row = {
            "atr_pct": "7",
            "avg_daily_turnover": "5000000",
            "abnormal_gap": "yes",
        }
        self.assertEqual(calculate_risk_score(row), 0)

    def test_missing_and_invalid_values_do_not_crash(self):
        row = {
            "atr_pct": "unknown",
            "avg_daily_turnover": "",
            "abnormal_gap": "",
        }
        self.assertEqual(calculate_risk_score(row), 0)

    def test_middle_quality_metrics(self):
        row = {
            "atr_pct": "4.5",
            "avg_daily_turnover": "25000000",
            "abnormal_gap": "false",
        }
        self.assertEqual(calculate_risk_score(row), 11)


if __name__ == "__main__":
    unittest.main()
