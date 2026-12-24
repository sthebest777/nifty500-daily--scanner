import unittest
from datetime import date

import pandas as pd

from nse_historical_downloader import parse_bhavcopy, parse_index_file, bhavcopy_url


class DownloaderParsingTests(unittest.TestCase):
    def test_legacy_bhavcopy_schema(self):
        csv = b"SYMBOL,SERIES,OPEN,HIGH,LOW,CLOSE,TOTTRDQTY\nABC, EQ,100,110,95,105,12345\nXYZ,BE,10,11,9,10,100\n"
        result = parse_bhavcopy(csv, "2023-01-02", {"ABC", "XYZ"})
        self.assertEqual(len(result), 1)
        self.assertEqual(result.iloc[0]["symbol"], "ABC")
        self.assertEqual(result.iloc[0]["volume"], 12345)

    def test_udiff_bhavcopy_schema(self):
        csv = b"TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol\nABC,EQ,100,110,95,105,12345\n"
        result = parse_bhavcopy(csv, "2025-01-02", {"ABC"})
        self.assertEqual(result.iloc[0]["close"], 105)

    def test_nifty500_index_schema(self):
        csv = b"Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value\nNIFTY 500,02-Jan-2025,20000,20200,19900,20100\nNIFTY 50,02-Jan-2025,22000,22100,21900,22050\n"
        result = parse_index_file(csv, "2025-01-02")
        self.assertEqual(result["close"], 20100)
        self.assertEqual(result["date"], "2025-01-02")

    def test_urls_switch_at_udiff_cutover(self):
        self.assertIn("20240708", bhavcopy_url(date(2024, 7, 8)))
        self.assertIn("cm08JUL2024bhav.csv.zip", bhavcopy_url(date(2024, 7, 7)))


if __name__ == "__main__":
    unittest.main()
