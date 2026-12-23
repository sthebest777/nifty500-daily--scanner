import unittest

from stock_selection.trade_levels import calculate_trade_levels


class TradeLevelTests(unittest.TestCase):
    def test_position_size_respects_one_percent_risk(self):
        result = calculate_trade_levels(500, 480)
        self.assertEqual(result["quantity"], 50)
        self.assertEqual(result["risk_amount"], 1000)
        self.assertEqual(result["position_value"], 25000)
        self.assertEqual(result["mode"], "PAPER ONLY")

    def test_position_value_never_exceeds_virtual_capital(self):
        result = calculate_trade_levels(1000, 900, virtual_capital=100000)
        self.assertLessEqual(result["position_value"], 100000)

    def test_target_uses_two_to_one_reward_risk(self):
        result = calculate_trade_levels(500, 480)
        self.assertEqual(result["target_price"], 540)

    def test_invalid_stop_or_prices_are_rejected(self):
        self.assertIsNone(calculate_trade_levels(500, 500))
        self.assertIsNone(calculate_trade_levels(500, 510))
        self.assertIsNone(calculate_trade_levels(0, 10))
        self.assertIsNone(calculate_trade_levels("bad", 10))

    def test_high_price_stock_is_capped_by_virtual_capital(self):
        result = calculate_trade_levels(10000, 9999)
        self.assertEqual(result["quantity"], 10)
        self.assertEqual(result["position_value"], 100000)
        self.assertLessEqual(result["position_value"], 100000)


if __name__ == "__main__":
    unittest.main()
