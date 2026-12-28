"""Cross-sectional swing momentum research. Daily bars, next-open entries, paper only."""
from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np
import pandas as pd

CAPITAL=100000.0
RISK=750.0
MAX_POS=5
MAX_VALUE=20000.0
COST=0.0015
MAX_HOLD=20
GAP=0.025

def load(p):
    d=pd.read_csv(p); d.columns=[str(c).lower().strip() for c in d.columns]
    req=["date","open","high","low","close","volume"]
    if not set(req).issubset(d.columns): raise ValueError(f"{p}: missing OHLCV")
    d["date"]=pd.to_datetime(d.date).dt.normalize()
    for c in req[1:]: d[c]=pd.to_numeric(d[c],errors="coerce")
    return d.dropna(subset=req).sort_values("date").drop_duplicates("date").set_index("date")

def prepare(root):
    b=load(Path(root)/"benchmark/NIFTY500.csv")
    b["sma200"]=b.close.rolling(200).mean()
    b["mom"]=b.close.shift(5)/b.close.shift(68)-1
    fs={}
    for p in sorted((Path(root)/"ohlcv").glob("*.csv")):
        d=load(p)
        c=d.close
        d["ema20"]=c.ewm(span=20,adjust=False).mean()
        d["sma50"]=c.rolling(50).mean()
        d["sma200"]=c.rolling(200).mean()
        prev=c.shift()
        tr=pd.concat([d.high-d.low,(d.high-prev).abs(),(d.low-prev).abs()],axis=1).max(axis=1)
        d["atr14"]=tr.rolling(14).mean()
        d["mom"]=c.shift(5)/c.shift(68)-1
        d["turnover20"]=(c*d.volume).shift().rolling(20).mean()
        d["vol20"]=c.pct_change().rolling(20).std()
        fs[p.stem.upper()]=d
    return b,fs

def backtest(root,start,end,out):
    b,fs=prepare(root)
    dates=[d for d in b.index if pd.Timestamp(start)<=d<=pd.Timestamp(end)]
    if not dates: raise ValueError(f"No sessions in {start}..{end}")
    # Build same-date cross-sectional ranks from completed bars only.
    ranks={}
    for date in dates:
        br=b.loc[date]
        if pd.isna(br.sma200) or pd.isna(br.mom) or br.close<=br.sma200: continue
        rows=[]
        for s,f in fs.items():
            if date not in f.index: continue
            r=f.loc[date]
            if any(pd.isna(r.get(k)) for k in ["mom","sma50","sma200","ema20","atr14","turnover20"]): continue
            if r.close<=r.sma50 or r.sma50<=r.sma200 or r.close<=r.ema20: continue
            if r.turnover20<50000000 or r.mom<=br.mom: continue
            # momentum scaled by realized volatility; higher score ranks stronger smoother trends
            score=(r.mom-br.mom)/max(float(r.vol20)*np.sqrt(63),0.01)
            rows.append((s,float(score),float(r.close),float(r.atr14)))
        if rows:
            rows.sort(key=lambda x:(-x[1],x[0]))
            ranks[date]=rows[:max(1,int(np.ceil(len(rows)*0.20)))]
    cash=CAPITAL; pos={}; pending=[]; trades=[]; curve=[]
    for i,date in enumerate(dates):
        # Manage existing holdings: gap-aware stop, then target, then trend/time exit.
        for s in list(pos):
            if date not in fs[s].index: continue
            p=pos[s]; r=fs[s].loc[date]; p["age"]+=1
            if r.low<=p["stop"]:
                fill=min(float(r.open),p["stop"]); reason="atr_stop"
            elif r.high>=p["target"]:
                fill=p["target"]; reason="target_2_5R"
            elif p["age"]>=MAX_HOLD:
                fill=float(r.close); reason="time_20"
            elif p["age"]>=2 and r.close<r.ema20:
                fill=float(r.close); reason="ema20_trend_exit"
            else: continue
            gross=p["qty"]*fill; cash+=gross*(1-COST)
            pnl=gross*(1-COST)-p["value"]*(1+COST)
            trades.append({"symbol":s,"entry_date":str(p["date"].date()),"exit_date":str(date.date()),
                "entry":round(p["entry"],2),"exit":round(fill,2),"qty":p["qty"],
                "pnl":round(pnl,2),"reason":reason,"holding_sessions":p["age"]})
            del pos[s]
        # Fill prior close's ranked signals at today's open.
        for sig in pending:
            s,score,signal_close,atr=sig
            if s in pos or len(pos)>=MAX_POS or s not in fs or date not in fs[s].index: continue
            r=fs[s].loc[date]; entry=float(r.open)
            if entry<=0 or entry>signal_close*(1+GAP): continue
            stop=entry-2.5*atr
            if stop<=0 or stop>=entry: continue
            risk_share=entry-stop
            qty=min(int(RISK/risk_share),int(MAX_VALUE/entry),int(cash/(entry*(1+COST))))
            if qty<=0: continue
            value=qty*entry; cash-=value*(1+COST)
            pos[s]={"date":date,"entry":entry,"value":value,"qty":qty,"stop":stop,
                    "target":entry+2.5*risk_share,"age":0,"score":score}
        pending=[]
        # Today's close generates orders for next session.
        if date in ranks:
            pending=ranks[date]
        mv=sum(p["qty"]*(float(fs[s].loc[date].close) if date in fs[s].index else p["entry"]) for s,p in pos.items())
        curve.append({"date":str(date.date()),"equity":cash+mv,"cash":cash,"positions":len(pos)})
    # Close open positions on final available close.
    if dates:
        endd=dates[-1]
        for s,p in list(pos.items()):
            if endd not in fs[s].index: continue
            fill=float(fs[s].loc[endd].close); gross=p["qty"]*fill; cash+=gross*(1-COST)
            pnl=gross*(1-COST)-p["value"]*(1+COST)
            trades.append({"symbol":s,"entry_date":str(p["date"].date()),"exit_date":str(endd.date()),
                "entry":round(p["entry"],2),"exit":round(fill,2),"qty":p["qty"],
                "pnl":round(pnl,2),"reason":"period_end","holding_sessions":p["age"]})
        if curve: curve[-1].update(equity=cash,cash=cash,positions=0)
    t=pd.DataFrame(trades); e=pd.DataFrame(curve)
    pn=t.pnl.tolist() if not t.empty else []
    gp=sum(x for x in pn if x>0); gl=abs(sum(x for x in pn if x<0))
    peak=CAPITAL; dd=0
    for x in e.equity if not e.empty else []:
        peak=max(peak,x); dd=max(dd,(peak-x)/peak if peak else 0)
    months={}
    if not t.empty:
        t["exit_month"]=pd.to_datetime(t.exit_date).dt.to_period("M").astype(str)
        months=t.groupby("exit_month").pnl.sum().round(2).to_dict()
    summary={"period":f"{start} to {end}","initial_capital":CAPITAL,"final_equity":round(cash,2),
        "net_pnl":round(cash-CAPITAL,2),"trades":len(pn),
        "win_rate_pct":round(100*sum(x>0 for x in pn)/len(pn),2) if pn else 0,
        "profit_factor":round(gp/gl,3) if gl else None,"max_drawdown_pct":round(dd*100,2),
        "avg_trade_pnl":round(float(np.mean(pn)),2) if pn else 0,
        "positive_months":sum(x>0 for x in months.values()),"months_ge_10000":sum(x>=10000 for x in months.values()),
        "monthly_pnl":months,"cost_per_side":COST,
        "warning":"Current constituent universe may have survivorship bias; split/bonus adjusted inputs only. Research, not a live track record."}
    od=Path(out); od.mkdir(parents=True,exist_ok=True)
    t.to_csv(od/"trades.csv",index=False); e.to_csv(od/"equity_curve.csv",index=False)
    (od/"summary.json").write_text(json.dumps(summary,indent=2,default=str))
    return summary

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--data-dir",default="nse-data"); ap.add_argument("--output",default="momentum_swing_results")
    a=ap.parse_args(); allr=[]
    windows=[("development","2019-10-01","2023-12-31"),("validation","2024-01-01","2025-12-31"),("holdout_2026","2026-01-01","2026-12-27")]
    for name,s,e in windows:
        r=backtest(a.data_dir,s,e,Path(a.output)/name); r["window"]=name; allr.append(r); print(json.dumps(r,default=str),flush=True)
    pd.DataFrame([{k:v for k,v in x.items() if k!="monthly_pnl"} for x in allr]).to_csv(Path(a.output)/"comparison.csv",index=False)
if __name__=="__main__": main()
