import unittest

from stock_selection.stock_ranking import rank_stock, rank_stocks


def full_row(symbol="TEST"):
    return {
        "symbol": symbol,
        "sales_growth_yoy_pct": "12",
        "profit_growth_yoy_pct": "20",
        "roe_pct": "18",
        "roce_pct": "20",
        "debt_equity": "0.3",
        "operating_cash_flow_positive": "yes",
        "close": "110",
        "sma10": "108",
        "sma21": "105",
        "relative_strength_pct": "7",
        "breakout_20d": "yes",
        "volume_ratio": "1.5",
        "rsi": "62",
        "atr_pct": "2.5",
        "avg_daily_turnover": "60000000",
        "abnormal_gap": "no",
    }


class StockRankingTests(unittest.TestCase):
    def test_full_score_is_excellent(self):
        result = rank_stock(full_row())
        self.assertEqual(result["total_score"], 100)
        self.assertEqual(result["category"], "EXCELLENT")
        self.assertTrue(result["data_complete"])

    def test_incomplete_data_is_not_eligible(self):
        row = full_row()
        row.pop("roe_pct")
        result = rank_stock(row)
        self.assertFalse(result["data_complete"])
        self.assertEqual(result["category"], "INCOMPLETE DATA")

    def test_components_sum_to_total(self):
        result = rank_stock(full_row())
        self.assertEqual(
            result["fundamental_score"]
            + result["technical_score"]
            + result["risk_score"],
            result["total_score"],
        )

    def test_complete_records_rank_ahead_of_incomplete_records(self):
        complete = full_row("COMPLETE")
        incomplete = full_row("INCOMPLETE")
        incomplete.pop("rsi")
        results = rank_stocks([incomplete, complete])
        self.assertEqual(results[0]["symbol"], "COMPLETE")
        self.assertEqual(results[1]["symbol"], "INCOMPLETE")


if __name__ == "__main__":
    unittest.main()
