import json, tempfile, unittest
from pathlib import Path
import pandas as pd
from build_adjusted_ohlcv import action_price_factor, build_adjusted

class AdjustedOHLCVTests(unittest.TestCase):
    def test_split_factor(self):
        self.assertAlmostEqual(action_price_factor({"type":"split","face_value_from":10,"face_value_to":2}),0.2)
    def test_bonus_factor(self):
        self.assertAlmostEqual(action_price_factor({"type":"bonus","ratio_num":1,"ratio_den":1}),0.5)
    def test_no_factor_for_demerger(self):
        self.assertIsNone(action_price_factor({"type":"demerger"}))
    def test_adjusts_only_pre_ex_date_and_volume_inverse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); src=root/"raw"; src.mkdir()
            pd.DataFrame([
                {"date":"2024-01-09","open":100,"high":110,"low":90,"close":100,"volume":1000},
                {"date":"2024-01-10","open":51,"high":55,"low":49,"close":52,"volume":2100},
            ]).to_csv(src/"ABC.csv",index=False)
            actions=[{"exchange":"NSE","symbol":"ABC","ex_date":"2024-01-10","type":"bonus","ratio_num":1,"ratio_den":1}]
            (root/"actions.json").write_text(json.dumps(actions))
            build_adjusted(src,root/"actions.json",root/"out",root/"events.csv")
            out=pd.read_csv(root/"out/ABC.csv")
            self.assertAlmostEqual(out.iloc[0]["close"],50)
            self.assertAlmostEqual(out.iloc[0]["volume"],2000)
            self.assertAlmostEqual(out.iloc[1]["close"],52)
            self.assertAlmostEqual(out.iloc[1]["volume"],2100)

if __name__=="__main__": unittest.main()
