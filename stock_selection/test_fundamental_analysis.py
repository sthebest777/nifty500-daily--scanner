import unittest

from stock_selection.fundamental_analysis import calculate_fundamental_score


class FundamentalScoreTests(unittest.TestCase):
    def test_strong_company_scores_full_marks(self):
        row = {
            "sales_growth_yoy_pct": "12",
            "profit_growth_yoy_pct": "20",
            "roe_pct": "18",
            "roce_pct": "20",
            "debt_equity": "0.3",
            "operating_cash_flow_positive": "yes",
        }
        self.assertEqual(calculate_fundamental_score(row), 35)

    def test_weak_company_scores_zero(self):
        row = {
            "sales_growth_yoy_pct": "0",
            "profit_growth_yoy_pct": "0",
            "roe_pct": "5",
            "roce_pct": "5",
            "debt_equity": "2",
            "operating_cash_flow_positive": "no",
        }
        self.assertEqual(calculate_fundamental_score(row), 0)

    def test_missing_values_do_not_receive_points(self):
        self.assertEqual(calculate_fundamental_score({}), 0)

    def test_invalid_numeric_values_do_not_receive_points(self):
        row = {
            "sales_growth_yoy_pct": "NA",
            "profit_growth_yoy_pct": "",
            "roe_pct": "unknown",
            "roce_pct": None,
            "debt_equity": "NA",
            "operating_cash_flow_positive": "no",
        }
        self.assertEqual(calculate_fundamental_score(row), 0)


if __name__ == "__main__":
    unittest.main()
