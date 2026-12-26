import unittest
from scanner import price_data_quality_reason


class PriceDataQualityTests(unittest.TestCase):
    def test_normal_price_relationship_passes(self):
        self.assertIsNone(price_data_quality_reason(105, 103, 100))

    def test_split_like_one_day_drop_is_quarantined(self):
        reason = price_data_quality_reason(50, 100, 99)
        self.assertIn("price discontinuity", reason)

    def test_extreme_close_to_average_mismatch_is_quarantined(self):
        reason = price_data_quality_reason(2900, 46500, 46525)
        self.assertTrue("price discontinuity" in reason or "21 DMA" in reason)

    def test_invalid_price_is_quarantined(self):
        reason = price_data_quality_reason(0, 100, 100)
        self.assertIn("invalid", reason)


if __name__ == "__main__":
    unittest.main()
