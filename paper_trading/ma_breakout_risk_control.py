"""Risk-controlled MA breakout portfolio experiment. Paper-only; not a live trading system."""
from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np
import pandas as pd

INITIAL=100000.0
MAX_SLOT=20000.0
MAX_POS=5
COST=0.0025
RISK_FRACTION=0.005
ATR_MULT=2.5
BREADTH_MIN=0.50
GAP_LIMIT=0.03

def load_symbol(path):
    d=pd.read_csv(path); d.columns=[str(c).strip().lower() for c in d.columns]
    aliases={"timestamp":"date","trading_date":"date","adj_close":"close","adj_open":"open"}
    d=d.rename(columns={k:v for k,v in aliases.items() if k in d.columns and v not in d.columns})
    req={"date","open","high","low","close","volume"}
    if not req.issubset(d.columns): return None
    d["date"]=pd.to_datetime(d.date,errors="coerce")
    for c in ["open","high","low","close","volume"]: d[c]=pd.to_numeric(d[c],errors="coerce")
    d=d.dropna(subset=list(req)).sort_values("date").drop_duplicates("date").reset_index(drop=True)
    if len(d)<220:return None
    for n in [30,50,100,200]: d[f"sma{n}"]=d.close.rolling(n).mean()
    prev=d.close.shift(1)
    tr=pd.concat([(d.high-d.low).abs(),(d.high-prev).abs(),(d.low-prev).abs()],axis=1).max(axis=1)
    d["atr14"]=tr.rolling(14).mean()
    d["prior_high20"]=d.high.shift(1).rolling(20).max()
    d["aligned"]=(d.close>=d.sma30)&(d.close>=d.sma50)&(d.close>=d.sma100)&(d.close>=d.sma200)
    d["signal"]=d.aligned&(d.close>d.prior_high20)
    d["ret20"]=d.close/d.close.shift(20)-1
    return d

def simulate(symbols):
    dates=sorted(set(pd.Timestamp(x).normalize() for d in symbols.values() for x in d.date))
    maps={s:{pd.Timestamp(x).normalize():i for i,x in enumerate(d.date)} for s,d in symbols.items()}
    breadth={}
    for dt in dates:
        vals=[]
        for s,d in symbols.items():
            i=maps[s].get(dt)
            if i is not None and pd.notna(d.sma200.iloc[i]): vals.append(bool(d.close.iloc[i]>=d.sma200.iloc[i]))
        breadth[dt]=sum(vals)/len(vals) if vals else 0.0
    cash=INITIAL; pos={}; trades=[]; curve=[]
    for dt in dates:
        # Stops and scheduled exits execute at today's open; intraday stop is checked using today's low.
        for s,p in list(pos.items()):
            d=symbols[s]; i=maps[s].get(dt)
            if i is None: continue
            o=float(d.open.iloc[i]); lo=float(d.low.iloc[i]); exit_px=None; reason=None
            if o<=p["stop"]: exit_px=o; reason="gap_stop"
            elif lo<=p["stop"]: exit_px=p["stop"]; reason="atr_stop"
            elif p["exit_idx"]==i: exit_px=o; reason="time_exit"
            if exit_px is None: continue
            proceeds=p["qty"]*exit_px*(1-COST); cash+=proceeds
            pnl=proceeds-p["invested"]
            trades.append({"symbol":s,"entry_date":p["entry_date"].date().isoformat(),"exit_date":dt.date().isoformat(),"exit_reason":reason,"invested":p["invested"],"net_pnl":pnl,"net_return_pct":100*pnl/p["invested"]})
            del pos[s]
        # No new exposure unless at least half of the available universe is above its 200DMA.
        if breadth[dt]>=BREADTH_MIN:
            cand=[]
            for s,d in symbols.items():
                i=maps[s].get(dt)
                if i is None or i<1 or not bool(d.signal.iloc[i-1]) or s in pos: continue
                op=float(d.open.iloc[i]); sigclose=float(d.close.iloc[i-1]); atr=float(d.atr14.iloc[i-1])
                if not np.isfinite(op) or op<=0 or op>sigclose*(1+GAP_LIMIT) or not np.isfinite(atr) or atr<=0: continue
                stop=op-ATR_MULT*atr
                if stop<=0: continue
                rank=float(d.ret20.iloc[i-1]) if pd.notna(d.ret20.iloc[i-1]) else -999
                cand.append((rank,s,i,op,stop))
            cand.sort(reverse=True)
            for rank,s,i,op,stop in cand:
                if len(pos)>=MAX_POS:break
                equity=cash+sum(p["qty"]*float(symbols[k].close.iloc[maps[k][dt]]) for k,p in pos.items() if dt in maps[k])
                risk_cash=max(0,equity*RISK_FRACTION)
                risk_per_share=op-stop
                allocation=min(MAX_SLOT,risk_cash*op/risk_per_share,cash)
                if allocation<1000:continue
                qty=allocation*(1-COST)/op; cash-=allocation
                d=symbols[s]; exit_i=min(i+10,len(d)-1)
                pos[s]={"qty":qty,"invested":allocation,"entry_date":dt,"stop":stop,"exit_idx":exit_i}
        equity=cash
        for s,p in pos.items():
            i=maps[s].get(dt)
            if i is not None: equity+=p["qty"]*float(symbols[s].close.iloc[i])
        curve.append({"date":dt.date().isoformat(),"equity":equity,"cash":cash,"positions":len(pos),"breadth_above_200dma":breadth[dt]})
    # Force-close remaining holdings at last available close.
    if dates:
        last=dates[-1]
        for s,p in list(pos.items()):
            d=symbols[s]; px=float(d.close.iloc[-1]); proceeds=p["qty"]*px*(1-COST); cash+=proceeds
            pnl=proceeds-p["invested"]
            trades.append({"symbol":s,"entry_date":p["entry_date"].date().isoformat(),"exit_date":last.date().isoformat(),"exit_reason":"end_of_data","invested":p["invested"],"net_pnl":pnl,"net_return_pct":100*pnl/p["invested"]})
    t=pd.DataFrame(trades); c=pd.DataFrame(curve)
    pnl=float(t.net_pnl.sum()) if len(t) else 0
    if not np.isclose(cash,INITIAL+pnl,atol=.02): raise RuntimeError("Cash/P&L reconciliation failed")
    dd=float((c.equity/c.equity.cummax()-1).min()*100) if len(c) else 0
    gp=float(t.loc[t.net_pnl>0,"net_pnl"].sum()) if len(t) else 0
    gl=abs(float(t.loc[t.net_pnl<0,"net_pnl"].sum())) if len(t) else 0
    summary={"trades":len(t),"final_equity":round(cash,2),"net_profit":round(pnl,2),"return_pct":round(100*pnl/INITIAL,2),"win_rate_pct":round(100*(t.net_pnl>0).mean(),2) if len(t) else 0,"profit_factor":round(gp/gl,3) if gl else None,"max_drawdown_pct":round(dd,2),"avg_trade_pct":round(float(t.net_return_pct.mean()),3) if len(t) else 0,"max_positions":int(c.positions.max()) if len(c) else 0,"ledger_check":"PASS"}
    return summary,t,c

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--data-dir",default="nse-data/ohlcv"); ap.add_argument("--out",default="ma_breakout_risk_control_results"); a=ap.parse_args()
    symbols={}
    for f in sorted(Path(a.data_dir).glob("*.csv")):
        try:d=load_symbol(f)
        except Exception:continue
        if d is not None and d.signal.any():symbols[f.stem]=d
    s,t,c=simulate(symbols); out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    yearly=[]
    if len(c):
        c["year"]=pd.to_datetime(c.date).dt.year
        for year,g in c.groupby("year"):
            start=float(g.equity.iloc[0]); end=float(g.equity.iloc[-1])
            peak=g.equity.cummax()
            year_dd=float((g.equity/peak-1).min()*100)
            gt=t[pd.to_datetime(t.exit_date).dt.year==year] if len(t) else pd.DataFrame()
            gp=float(gt.loc[gt.net_pnl>0,"net_pnl"].sum()) if len(gt) else 0.0
            gl=abs(float(gt.loc[gt.net_pnl<0,"net_pnl"].sum())) if len(gt) else 0.0
            yearly.append({"year":int(year),"start_equity":round(start,2),"end_equity":round(end,2),"year_return_pct":round((end/start-1)*100,2) if start else 0,"trades_closed":len(gt),"win_rate_pct":round(100*(gt.net_pnl>0).mean(),2) if len(gt) else 0,"profit_factor":round(gp/gl,3) if gl else None,"within_year_drawdown_pct":round(year_dd,2)})
    report={"strategy":"MA30/50/100/200 alignment + prior 20-session high breakout; breadth >=50% above 200DMA; 2.5 ATR initial stop; 0.5% equity risk budget per trade; max ₹20k position; max 5 positions; max 10-session time exit; 0.25% cost each side","symbols_with_signals":len(symbols),"results":s,"yearly_breakdown":yearly,"caveats":["Yearly figures are diagnostic, not a true untouched holdout; parameters were selected before this analysis.","Breadth uses the available current-constituent history, so survivorship bias remains.","ATR stop is simulated from daily OHLC; intraday stop ordering cannot be fully reconstructed from daily bars.","Gap-through-stop losses can exceed planned risk.","Costs are a flat estimate, not exact broker taxes and charges.","No profitability or future performance is guaranteed."]}
    (out/"summary.json").write_text(json.dumps(report,indent=2))
    if len(t):t.to_csv(out/"trades.csv",index=False)
    if len(c):c.to_csv(out/"equity_curve.csv",index=False)
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
