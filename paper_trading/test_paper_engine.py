import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paper_engine as engine


class PaperEngineTests(unittest.TestCase):
    def test_initial_state_uses_requested_capital(self):
        state = engine.empty_state()
        self.assertEqual(state["cash"], 100000.0)
        self.assertEqual(state["initial_capital"] * engine.RISK_FRACTION, 750.0)

    def test_position_size_respects_risk_budget(self):
        qty = engine.calculate_quantity(100000, 100, 95, 1000, 20000)
        self.assertEqual(qty, 200)
        self.assertLessEqual(qty * (100 - 95), 1000)

    def test_position_size_respects_cash(self):
        qty = engine.calculate_quantity(5000, 100, 95, 1000, 20000)
        self.assertLessEqual(qty * 100 * (1 + engine.ESTIMATED_COST_RATE), 5000)

    def test_invalid_stop_returns_zero_quantity(self):
        self.assertEqual(engine.calculate_quantity(100000, 100, 100, 1000, 20000), 0)

    def test_stop_wins_if_both_levels_hit(self):
        position = {"stop_price": 95, "target_price": 110}
        bar = {"open": 100, "high": 112, "low": 94, "close": 108}
        self.assertEqual(engine.choose_exit(position, bar, 3), (95, "STOP_LOSS"))

    def test_ten_percent_target_active_from_first_session(self):
        position = {"stop_price": 95, "target_price": 110}
        bar = {"open": 100, "high": 112, "low": 99, "close": 111}
        self.assertEqual(engine.choose_exit(position, bar, 1), (110, "TARGET"))

    def test_fixed_five_percent_stop_and_ten_percent_target(self):
        entry = 200.0
        stop = entry * 0.95
        target = entry * 1.10
        self.assertAlmostEqual(stop, 190.0)
        self.assertAlmostEqual(target, 220.0)
        qty = engine.calculate_quantity(100000, entry, stop, 750, 20000)
        self.assertEqual(qty, 75)

    def test_time_exit_after_twenty_sessions(self):
        position = {"stop_price": 95, "target_price": 120}
        bar = {"open": 100, "high": 105, "low": 99, "close": 103}
        self.assertEqual(engine.choose_exit(position, bar, 20), (103, "TIME_EXIT_20_SESSIONS"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
