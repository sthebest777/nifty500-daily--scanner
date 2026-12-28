"""Test the screenshot's Nifty 500 30/50/100/200 DMA alignment filter.
Signal: first close at/above all four SMAs. Entry: next session open.
Exits: next open after 7 or 10 completed holding sessions. Paper research only.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np
import pandas as pd

COST_PER_SIDE=0.001
CAPITAL=100000.0
SLOT=20000.0
MAX_POS=5

def load_file(p):
    d=pd.read_csv(p)
    d.columns=[str(c).strip().lower() for c in d.columns]
    aliases={"timestamp":"date","trading_date":"date","adj_close":"close","adj_open":"open"}
    d=d.rename(columns={k:v for k,v in aliases.items() if k in d.columns and v not in d.columns})
    need={"date","open","high","low","close","volume"}
    if not need.issubset(d.columns): return None
    d["date"]=pd.to_datetime(d["date"],errors="coerce")
    for c in ["open","high","low","close","volume"]: d[c]=pd.to_numeric(d[c],errors="coerce")
    d=d.dropna(subset=list(need)).sort_values("date").drop_duplicates("date").reset_index(drop=True)
    if len(d)<220: return None
    for n in [30,50,100,200]: d[f"sma{n}"]=d.close.rolling(n).mean()
    aligned=(d.close>=d.sma30)&(d.close>=d.sma50)&(d.close>=d.sma100)&(d.close>=d.sma200)
    d["signal"]=aligned & ~aligned.shift(1,fill_value=False)
    return d

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--data-dir",default="nse-data/ohlcv")
    ap.add_argument("--out",default="ma_alignment_results")
    a=ap.parse_args()
    rows=[]
    for p in sorted(Path(a.data_dir).glob("*.csv")):
        try: d=load_file(p)
        except Exception: continue
        if d is None: continue
        sym=p.stem
        ix=np.flatnonzero(d.signal.to_numpy())
        for i in ix:
            entry_i=i+1
            if entry_i>=len(d): continue
            entry=float(d.open.iloc[entry_i])
            if not np.isfinite(entry) or entry<=0: continue
            for hold in [7,10]:
                exit_i=entry_i+hold
                if exit_i>=len(d): continue
                exitp=float(d.open.iloc[exit_i])
                gross=exitp/entry-1
                net=(exitp*(1-COST_PER_SIDE))/(entry*(1+COST_PER_SIDE))-1
                future=d.iloc[entry_i:exit_i+1]
                rows.append({"symbol":sym,"signal_date":d.date.iloc[i].date().isoformat(),
                    "entry_date":d.date.iloc[entry_i].date().isoformat(),"exit_date":d.date.iloc[exit_i].date().isoformat(),
                    "hold_sessions":hold,"entry":entry,"exit":exitp,"gross_return_pct":gross*100,
                    "net_return_pct":net*100,"mfe_pct":(future.high.max()/entry-1)*100,
                    "mae_pct":(future.low.min()/entry-1)*100})
    out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    df=pd.DataFrame(rows)
    df.to_csv(out/"trade_samples.csv",index=False)
    summaries=[]
    for hold in [7,10]:
        x=df[df.hold_sessions==hold] if not df.empty else pd.DataFrame()
        if x.empty: s={"hold_sessions":hold,"trades":0}
        else:
            r=x.net_return_pct
            s={"hold_sessions":hold,"trades":len(x),"win_rate_pct":round((r>0).mean()*100,2),
               "avg_net_return_pct":round(r.mean(),3),"median_net_return_pct":round(r.median(),3),
               "hit_10pct_pct":round((r>=10).mean()*100,2),"hit_20pct_pct":round((r>=20).mean()*100,2),
               "profit_factor":round(r[r>0].sum()/abs(r[r<0].sum()),3) if (r<0).any() else None,
               "avg_mfe_pct":round(x.mfe_pct.mean(),3),"avg_mae_pct":round(x.mae_pct.mean(),3),
               "p5_net_return_pct":round(r.quantile(.05),3),"p95_net_return_pct":round(r.quantile(.95),3)}
        summaries.append(s)
    (out/"summary.json").write_text(json.dumps({"rule":"first daily close >= SMA30, SMA50, SMA100 and SMA200; next-open entry; fixed 7/10-session next-open exit; 0.10% cost per side","data_files":len(list(Path(a.data_dir).glob("*.csv"))),"results":summaries,"caveats":["Repeated qualifying days are suppressed until alignment becomes false and true again.","This tests the visible moving-average filter, not the undefined breakout trigger or magic filters.","Trade samples overlap across stocks and dates; summary is event-level, not a constrained portfolio equity curve.","Current constituent universe can introduce survivorship bias.","Adjusted OHLCV quality depends on the upstream artifact."]},indent=2))
    print((out/"summary.json").read_text())
if __name__=="__main__": main()
