import json, tempfile, unittest
from pathlib import Path
import pandas as pd
from corporate_action_reconciliation import reconcile

class ReconciliationTests(unittest.TestCase):
    def test_exact_date_match_and_no_price_adjustment(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            flagged=pd.DataFrame([{"symbol":"ABC","date":"2024-01-10","close":50,"close_return_pct":-50}])
            flagged.to_csv(d/"flagged.csv",index=False)
            (d/"actions.json").write_text(json.dumps([{"symbol":"ABC","exDate":"10-Jan-2024","raw_subject":"Bonus 1:1","type":"bonus","ex_date":"2024-01-10","isin":"INE000A01000"}]))
            out=reconcile(d/"flagged.csv",d/"actions.json",d/"out.csv")
            self.assertEqual(out.iloc[0]["reconciliation"],"BONUS")
            self.assertEqual(out.iloc[0]["adjustment_status"],"NOT_ADJUSTED_MANUAL_VERIFICATION_REQUIRED")
            self.assertEqual(out.iloc[0]["close"],50)

    def test_unmatched_event_remains_unmatched(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            pd.DataFrame([{"symbol":"ABC","date":"2024-01-10","close":50}]).to_csv(d/"flagged.csv",index=False)
            (d/"actions.json").write_text("[]")
            out=reconcile(d/"flagged.csv",d/"actions.json",d/"out.csv")
            self.assertEqual(out.iloc[0]["reconciliation"],"NO_EXACT_ACTION_MATCH")

if __name__ == "__main__": unittest.main()
