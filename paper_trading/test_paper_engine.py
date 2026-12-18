import unittest

from paper_engine import calculate_quantity, resolve_exit


class PaperEngineTests(unittest.TestCase):
    def test_risk_sizing_respects_one_percent_risk(self):
        qty = calculate_quantity(equity=100000, cash=100000, entry_price=100,
                                 stop_distance=10, risk_fraction=0.01, cost_rate=0)
        self.assertEqual(qty, 100)
        self.assertLessEqual(qty * 10, 1000)

    def test_cash_limits_quantity(self):
        qty = calculate_quantity(equity=100000, cash=500, entry_price=100,
                                 stop_distance=1, risk_fraction=0.01, cost_rate=0)
        self.assertEqual(qty, 5)

    def test_invalid_inputs_return_zero(self):
        self.assertEqual(calculate_quantity(100000, 100000, 100, 0), 0)

    def test_stop_first_when_both_stop_and_target_hit(self):
        price, reason = resolve_exit(100, 120, 80, 105, 90, 110)
        self.assertEqual(price, 90)
        self.assertEqual(reason, "STOP_LOSS_BOTH_HIT")

    def test_gap_through_stop_fills_at_open(self):
        price, reason = resolve_exit(85, 95, 80, 90, 90, 110)
        self.assertEqual(price, 85)
        self.assertEqual(reason, "STOP_LOSS_GAP")

    def test_target_hit(self):
        price, reason = resolve_exit(100, 115, 95, 112, 90, 110)
        self.assertEqual(price, 110)
        self.assertEqual(reason, "TARGET")


if __name__ == "__main__":
    unittest.main()
