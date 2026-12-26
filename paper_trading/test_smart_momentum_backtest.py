import unittest
import pandas as pd
from pathlib import Path
import tempfile
from smart_momentum_backtest import load_frame, features

class SmartMomentumTests(unittest.TestCase):
    def test_load_sorts_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"x.csv"
            pd.DataFrame({"date":["2020-01-02","2020-01-01","2020-01-01"],"open":[2,1,1],"high":[2,1,1],"low":[2,1,1],"close":[2,1,1],"volume":[2,1,1]}).to_csv(p,index=False)
            d=load_frame(p)
            self.assertEqual(len(d),2)
            self.assertTrue(d.date.is_monotonic_increasing)

    def test_features_do_not_use_future_close(self):
        dates=pd.date_range("2020-01-01",periods=260,freq="B")
        close=pd.Series(range(100,360),dtype=float)
        raw=pd.DataFrame({"date":dates,"open":close,"high":close+1,"low":close-1,"close":close,"volume":100000})
        bench=pd.Series(close.values,index=dates)
        f=features(raw,bench)
        cut=220
        changed=raw.copy(); changed.loc[cut+1:,"close"]*=3; changed.loc[cut+1:,"high"]*=3; changed.loc[cut+1:,"low"]*=3
        f2=features(changed,bench)
        self.assertAlmostEqual(f.loc[cut,"ret63"],f2.loc[cut,"ret63"])
        self.assertAlmostEqual(f.loc[cut,"prior_high20"],f2.loc[cut,"prior_high20"])

    def test_relative_strength_feature_is_computed(self):
        dates=pd.date_range("2020-01-01",periods=260,freq="B")
        close=pd.Series(range(100,360),dtype=float)
        raw=pd.DataFrame({"date":dates,"open":close,"high":close+1,"low":close-1,"close":close,"volume":100000})
        bench=pd.Series(close.values,index=dates)
        result=features(raw,bench)
        self.assertIn("rs63",result.columns)
        self.assertTrue(result["rs63"].notna().any())

if __name__=="__main__": unittest.main()
