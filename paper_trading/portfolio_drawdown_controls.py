"""Portfolio drawdown circuit-breaker and volatility-scaled sizing experiments."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd
from . import smart_momentum_backtest as m

def run_controlled(frames, bench, panel, start, end, mode, out):
    signals=m.make_signals(frames,bench,panel,"both",.30)
    dates=[d for d in bench.index if pd.Timestamp(start)<=d<=pd.Timestamp(end)]
    cash=m.CAPITAL; positions={}; trades=[]; curve=[]; pending=[]
    peak=m.CAPITAL; halted=False
    for date in dates:
        for sym in list(positions):
            p=positions[sym]; f=frames[sym]
            if date not in f.index: continue
            bar=f.loc[date]; p["age"]+=1
            if bar.low<=p["stop"]: fill=min(float(bar.open),p["stop"]); reason="stop"
            elif bar.high>=p["target"]: fill=p["target"]; reason="target"
            elif p["age"]>=m.MAX_HOLD: fill=float(bar.close); reason="time"
            else: continue
            gross=p["qty"]*fill; fee=gross*m.COST_PER_SIDE
            pnl=gross-fee-p["entry_value"]*(1+m.COST_PER_SIDE); cash+=gross-fee
            trades.append({"symbol":sym,"entry_date":str(p["entry_date"].date()),"exit_date":str(date.date()),"pnl":round(pnl,2),"reason":reason})
            del positions[sym]
        mv=sum(p["qty"]*(float(frames[s].loc[date].close) if date in frames[s].index else p["entry"]) for s,p in positions.items())
        equity=cash+mv; peak=max(peak,equity); dd=(peak-equity)/peak if peak else 0
        if mode=="circuit":
            if dd>=.08: halted=True
            elif halted and dd<=.06: halted=False
            risk_mult=0.5 if dd>=.05 else 1.0
            if halted: risk_mult=0.0
        else: risk_mult=1.0
        for sig in sorted(pending,key=lambda x:-x["score"]):
            sym=sig["symbol"]
            if halted or sym in positions or len(positions)>=m.MAX_POSITIONS or sym not in frames or date not in frames[sym].index: continue
            bar=frames[sym].loc[date]; entry=float(bar.open)
            if entry<=0 or entry>sig["signal_close"]*(1+m.GAP_LIMIT): continue
            stopdist=entry-sig["stop"]
            if stopdist<=0: continue
            risk_budget=750.0*risk_mult
            if mode=="volatility":
                # volatility estimate from completed signal-day data, target 30% annualized;
                # clamp sizing multiplier to avoid extreme leverage.
                row=frames[sym].loc[pd.Timestamp(sig["signal_date"])]
                vol=float(row.volatility20) if pd.notna(row.volatility20) else .30
                vol_mult=float(np.clip(.30/max(vol,.01),.50,1.25))
                risk_budget*=vol_mult
            qty=min(int(risk_budget/stopdist),int(m.MAX_ALLOCATION/entry),int(cash/(entry*(1+m.COST_PER_SIDE))))
            if qty<=0: continue
            value=qty*entry; cash-=value*(1+m.COST_PER_SIDE)
            positions[sym]={"qty":qty,"entry":entry,"entry_value":value,"stop":sig["stop"],"target":entry+2.5*stopdist,"age":0,"entry_date":date,"family":sig["family"]}
        pending=[]
        if date in signals:
            pending=[dict(x,signal_date=str(date)) for x in signals[date]]
        mv=sum(p["qty"]*(float(frames[s].loc[date].close) if date in frames[s].index else p["entry"]) for s,p in positions.items())
        curve.append({"date":str(date.date()),"equity":cash+mv,"cash":cash,"open_positions":len(positions),"drawdown_pct":100*max(0,(peak-(cash+mv))/peak)})
    for sym,p in list(positions.items()):
        f=frames[sym]; eligible=f[f.date<=dates[-1]]
        if eligible.empty: continue
        bar=eligible.iloc[-1]; fill=float(bar.close); gross=p["qty"]*fill; fee=gross*m.COST_PER_SIDE
        pnl=gross-fee-p["entry_value"]*(1+m.COST_PER_SIDE); cash+=gross-fee
        trades.append({"symbol":sym,"entry_date":str(p["entry_date"].date()),"exit_date":str(bar.date.date()),"pnl":round(pnl,2),"reason":"end"})
    if curve: curve[-1].update(equity=cash,cash=cash,open_positions=0)
    pnls=[t["pnl"] for t in trades]; wins=sum(x for x in pnls if x>0); losses=abs(sum(x for x in pnls if x<0))
    peak=m.CAPITAL; dd=0
    for pt in curve:
        peak=max(peak,pt["equity"]); dd=max(dd,(peak-pt["equity"])/peak)
    summary={"period":f"{start} to {end}","variant":mode,"final_equity":round(cash,2),"net_profit":round(cash-m.CAPITAL,2),"trades":len(trades),"win_rate_pct":round(100*sum(x>0 for x in pnls)/len(pnls),2) if pnls else 0,"profit_factor":round(wins/losses,3) if losses else None,"max_drawdown_pct":round(dd*100,2),"cost_per_side":m.COST_PER_SIDE}
    folder=Path(out); folder.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(trades).to_csv(folder/"trades.csv",index=False); pd.DataFrame(curve).to_csv(folder/"equity_curve.csv",index=False)
    (folder/"summary.json").write_text(json.dumps(summary,indent=2))
    return summary

def main():
    frames,bench,panel=m.prepare("nse-data","nse-data/benchmark/NIFTY500.csv")
    rows=[]
    for period,start,end in [("development","2019-10-01","2023-12-31"),("validation","2024-01-01","2025-12-31")]:
        for mode in ["baseline","volatility","circuit"]:
            if mode=="baseline":
                result=m.run("nse-data","nse-data/benchmark/NIFTY500.csv",start,end,"both",.30,2.5,Path("portfolio_control_results")/f"{period}_{mode}")
            else:
                result=run_controlled(frames,bench,panel,start,end,mode,Path("portfolio_control_results")/f"{period}_{mode}")
            rows.append({"period":period,**result}); print(json.dumps(rows[-1]),flush=True)
    df=pd.DataFrame(rows); df.to_csv("portfolio_control_results/comparison.csv",index=False)
    Path("portfolio_control_results/comparison.json").write_text(json.dumps(rows,indent=2))

if __name__=="__main__": main()
