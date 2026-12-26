import sys
import unittest
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paper_signal import generate_paper_signal


class PaperSignalTests(unittest.TestCase):
    def test_no_signal_is_explicit(self):
        dates = pd.bdate_range("2024-01-01", periods=60)
        spot = pd.DataFrame({"date": dates, "close": [100.0] * 60})
        options = pd.DataFrame(columns=["date", "expiry", "strike", "option_type", "open", "high", "low", "close", "volume", "open_interest", "lot_size"])
        result = generate_paper_signal(spot, options)
        self.assertEqual(result["status"], "NO_SIGNAL")


if __name__ == "__main__":
    unittest.main()
