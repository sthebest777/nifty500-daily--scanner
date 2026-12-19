import datetime as dt, sys, unittest
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ema5_engine as e
IST=ZoneInfo("Asia/Kolkata")
class Tests(unittest.TestCase):
 def setUp(self): self.s=e.empty_state(); self.t=dt.datetime(2026,12,18,10,0,tzinfo=IST)
 def b(self,o,h,l,c,ema=100): return {"open":o,"high":h,"low":l,"close":c,"ema5":ema}
 def test_no_touch(self):
  self.assertTrue(e.qualifies(self.b(103,105,101,104)))
  self.assertFalse(e.qualifies(self.b(103,105,100,104)))
 def test_alert_and_update(self):
  x=e.process_bar(self.s,"X.NS",self.b(103,105,102,104),self.t); self.assertEqual(x["event"],"ALERT")
  e.process_bar(self.s,"X.NS",self.b(104,107,103,106),self.t+dt.timedelta(minutes=5))
  self.assertEqual(self.s["alerts"]["X.NS"]["low"],103)
  self.assertEqual(self.s["alerts"]["X.NS"]["high"],107)
 def test_short_entry_and_3r(self):
  e.process_bar(self.s,"X.NS",self.b(103,105,102,104),self.t)
  x=e.process_bar(self.s,"X.NS",self.b(102,103,100,101),self.t+dt.timedelta(minutes=5))
  self.assertEqual(x["event"],"SHORT_ENTRY"); p=self.s["open_positions"][0]
  self.assertEqual(p["entry_price"],102); self.assertEqual(p["stop_price"],105); self.assertEqual(p["target_price"],93)
 def test_cancel_invalid_alert(self):
  e.process_bar(self.s,"X.NS",self.b(103,105,102,104),self.t)
  e.process_bar(self.s,"X.NS",self.b(102,104,102,103,ema=102),self.t+dt.timedelta(minutes=5))
  self.assertNotIn("X.NS",self.s["alerts"])
 def test_stop_first_when_both_levels_hit(self):
  self.s["cash"]=80000; self.s["open_positions"]=[{"symbol":"X.NS","entry_price":100,"quantity":10,"stop_price":105,"target_price":85,"last_price":100}]
  x=e.process_bar(self.s,"X.NS",self.b(100,106,84,95),self.t)
  self.assertEqual(x["event"],"STOP_LOSS"); self.assertEqual(self.s["trades"][-1]["exit_price"],105)
 def test_intraday_square_off(self):
  self.s["cash"]=80000; self.s["open_positions"]=[{"symbol":"X.NS","entry_price":100,"quantity":10,"stop_price":110,"target_price":70,"last_price":100}]
  t=dt.datetime(2026,12,18,15,20,tzinfo=IST)
  x=e.process_bar(self.s,"X.NS",self.b(99,100,98,99),t)
  self.assertEqual(x["event"],"INTRADAY_SQUARE_OFF"); self.assertFalse(self.s["open_positions"])
 def test_risk_sizing(self):
  q=e.quantity(100000,100,105); self.assertGreater(q,0); self.assertLessEqual(q*5,1000); self.assertLessEqual(q*100,20000)
if __name__=="__main__": unittest.main()
