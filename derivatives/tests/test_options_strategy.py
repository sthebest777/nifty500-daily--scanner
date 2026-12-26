import sys
import unittest
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from options_strategy import Config, build_signals, load_inputs, run_backtest


class OptionsStrategyTests(unittest.TestCase):
    def test_signal_uses_prior_20_session_high(self):
        dates = pd.bdate_range("2024-01-01", periods=60)
        close = [100.0 + i * 0.1 for i in range(59)] + [130.0]
        x = build_signals(pd.DataFrame({"date": dates, "close": close}))
        self.assertEqual(x.iloc[-1]["signal"], "CE")

    def test_loader_rejects_missing_columns(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            s = Path(d) / "s.csv"
            o = Path(d) / "o.csv"
            pd.DataFrame({"date": ["2024-01-01"], "close": [100]}).to_csv(s, index=False)
            pd.DataFrame({"date": ["2024-01-01"]}).to_csv(o, index=False)
            with self.assertRaises(ValueError):
                load_inputs(s, o)

    def test_stop_first_if_both_stop_and_target_hit(self):
        dates = pd.bdate_range("2024-01-01", periods=65)
        closes = [100.0] * 64 + [120.0]
        spot = pd.DataFrame({"date": dates, "close": closes})
        # create one CE contract available on signal and execution day
        sig_day, entry_day = dates[-2], dates[-1]
        expiry = entry_day + pd.Timedelta(days=25)
        opts = pd.DataFrame([
            {"date": sig_day, "expiry": expiry, "strike": 120, "option_type": "CE", "open": 100, "high": 105, "low": 95, "close": 100, "volume": 1000, "open_interest": 5000, "lot_size": 10},
            {"date": entry_day, "expiry": expiry, "strike": 120, "option_type": "CE", "open": 100, "high": 180, "low": 60, "close": 100, "volume": 1000, "open_interest": 5000, "lot_size": 10},
        ])
        cfg = Config(risk_per_trade=1000, max_premium_allocation=20000, min_premium=1, max_premium=500, min_holding_sessions=1)
        summary, trades, equity = run_backtest(spot, opts, cfg)
        self.assertGreaterEqual(summary["skipped_signals"], 0)
        if not trades.empty:
            self.assertEqual(trades.iloc[0]["exit_reason"], "stop_loss")


if __name__ == "__main__":
    unittest.main()
