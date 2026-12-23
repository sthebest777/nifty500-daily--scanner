import unittest

from stock_selection.technical_analysis import calculate_technical_score


class TechnicalScoreTests(unittest.TestCase):
    def test_strong_technical_setup_scores_full_marks(self):
        row = {
            "close": "110",
            "sma10": "108",
            "sma21": "105",
            "relative_strength_pct": "7",
            "breakout_20d": "yes",
            "volume_ratio": "1.5",
            "rsi": "62",
        }
        self.assertEqual(calculate_technical_score(row), 50)

    def test_no_signals_scores_zero(self):
        row = {
            "close": "90",
            "sma10": "100",
            "sma21": "105",
            "relative_strength_pct": "-3",
            "breakout_20d": "no",
            "volume_ratio": "0.8",
            "rsi": "40",
        }
        self.assertEqual(calculate_technical_score(row), 0)

    def test_missing_or_invalid_data_does_not_crash_or_award_points(self):
        row = {
            "close": "NA",
            "sma10": "",
            "sma21": None,
            "relative_strength_pct": "unknown",
            "breakout_20d": "no",
            "volume_ratio": "",
            "rsi": "not available",
        }
        self.assertEqual(calculate_technical_score(row), 0)

    def test_partial_signals(self):
        row = {
            "close": "110",
            "sma10": "108",
            "sma21": "105",
            "relative_strength_pct": "2",
            "breakout_20d": "false",
            "volume_ratio": "1.1",
            "rsi": "53",
        }
        self.assertEqual(calculate_technical_score(row), 27)


if __name__ == "__main__":
    unittest.main()
