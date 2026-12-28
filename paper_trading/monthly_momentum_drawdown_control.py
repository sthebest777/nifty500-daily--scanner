"""Monthly momentum portfolio with close-triggered, next-open portfolio drawdown stop.
Paper-only research. Runs 10%, 12%, and 15% stop variants on identical windows.
"""
"""Monthly long-only cross-sectional momentum portfolio research. Paper only."""
from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np
import pandas as pd

START_CAPITAL=100000.0
N_HOLD=20
COST=0.0015  # each side; conservative all-in turnover charge
MIN_TURNOVER=5_00_00_000

def read_bars(path):
    d=pd.read_csv(path); d.columns=[str(c).lower().strip() for c in d.columns]
    required=["date","open","high","low","close","volume"]
    if not set(required).issubset(d.columns): raise ValueError(f"{path}: missing OHLCV")
    d["date"]=pd.to_datetime(d.date).dt.normalize()
    for c in required[1:]: d[c]=pd.to_numeric(d[c],errors="coerce")
    return d.dropna(subset=required).sort_values("date").drop_duplicates("date").set_index("date")

def load_universe(root):
    root=Path(root); bench=read_bars(root/"benchmark/NIFTY500.csv")
    bench["sma200"]=bench.close.rolling(200).mean()
    stocks={}
    for p in sorted((root/"ohlcv").glob("*.csv")):
        d=read_bars(p); c=d.close
        d["sma200"]=c.rolling(200).mean()
        d["mom12_1"]=c.shift(21)/c.shift(252)-1
        d["turnover20"]=(c*d.volume).rolling(20).mean()
        stocks[p.stem.upper()]=d
    return bench,stocks

def run_period(root,start,end,out,drawdown_stop=0.15):
    bench,stocks=load_universe(root)
    dates=bench.index[(bench.index>=pd.Timestamp(start))&(bench.index<=pd.Timestamp(end))]
    if len(dates)==0: raise ValueError(f"No benchmark sessions in {start}..{end}")
    # Rebalance at first available session of each calendar month, using prior close only.
    month_first=pd.Series(dates,index=dates).groupby(pd.Index(dates).to_period("M")).first().tolist()
    rebalance=set(month_first)
    holdings={}; cash=START_CAPITAL; curve=[]; trades=[]; monthly=[]; peak_equity=START_CAPITAL; stop_pending=False; halted=False; stop_triggers=0
    for i,dt in enumerate(dates):
        # Portfolio-level trailing stop: signal on close, execute at next session open.
        if stop_pending:
            for sym,h in list(holdings.items()):
                f=stocks[sym]
                if dt in f.index:
                    px=float(f.loc[dt,"open"])
                    proceeds=h["qty"]*px*(1-COST); cash+=proceeds
                    pnl=h["qty"]*px-h["cost_basis"]-h["entry_cost"]-h["qty"]*px*COST
                    trades.append({"symbol":sym,"entry_date":h["entry_date"],"exit_date":str(dt.date()),
                                   "pnl":round(pnl,2),"gross_exit":round(h["qty"]*px,2),"exit_reason":"portfolio_drawdown_stop"})
            holdings={}; halted=True; stop_pending=False; stop_triggers+=1
        # Monthly rebalance: sell existing portfolio at today's open, then buy ranked names.
        if dt in rebalance and i>0:
            old_equity=cash
            for sym,h in list(holdings.items()):
                f=stocks[sym]
                if dt in f.index:
                    px=float(f.loc[dt,"open"])
                    proceeds=h["qty"]*px*(1-COST); pnl=h["qty"]*px-h["cost_basis"]
                    trades.append({"symbol":sym,"entry_date":h["entry_date"],"exit_date":str(dt.date()),
                                   "pnl":round(pnl-h["entry_cost"]-h["qty"]*px*COST,2),"gross_exit":round(h["qty"]*px,2),"exit_reason":"monthly_rebalance"})
                    cash+=proceeds
            holdings={}
            # Signals use previous completed benchmark and stock bars; no look-ahead.
            prev=dates[i-1]
            br=bench.loc[prev]
            picks=[]
            if halted and pd.notna(br.sma200) and br.close>br.sma200:
                halted=False
            if not halted and pd.notna(br.sma200) and br.close>br.sma200:
                for sym,f in stocks.items():
                    if prev not in f.index: continue
                    r=f.loc[prev]
                    if pd.isna(r.sma200) or pd.isna(r.mom12_1) or pd.isna(r.turnover20): continue
                    if r.close>r.sma200 and r.mom12_1>0 and r.turnover20>=MIN_TURNOVER:
                        picks.append((sym,float(r.mom12_1)))
            picks.sort(key=lambda x:(-x[1],x[0])); picks=picks[:N_HOLD]
            # Equal-weight at current open; rebalance cost deducted on purchases.
            if picks:
                alloc=cash/len(picks)
                for sym,score in picks:
                    f=stocks[sym]
                    if dt not in f.index: continue
                    px=float(f.loc[dt,"open"])
                    qty=int(alloc/(px*(1+COST)))
                    if qty<=0: continue
                    debit=qty*px*(1+COST); cash-=debit
                    holdings[sym]={"qty":qty,"cost_basis":qty*px,"entry_cost":qty*px*COST,
                                   "entry_date":str(dt.date()),"score":score}
        # Mark to market at close.
        mv=0.0
        for sym,h in holdings.items():
            f=stocks[sym]
            if dt in f.index: mv+=h["qty"]*float(f.loc[dt,"close"])
        equity=cash+mv
        curve.append({"date":str(dt.date()),"equity":equity,"cash":cash,"holdings":len(holdings)})
        peak_equity=max(peak_equity,equity)
        if drawdown_stop>0 and not stop_pending and not halted and equity<=peak_equity*(1-drawdown_stop):
            stop_pending=True
    # Liquidate at final close, include exit costs.
    final=dates[-1]
    for sym,h in list(holdings.items()):
        f=stocks[sym]
        if final in f.index:
            px=float(f.loc[final,"close"]); cash+=h["qty"]*px*(1-COST)
            trades.append({"symbol":sym,"entry_date":h["entry_date"],"exit_date":str(final.date()),
                           "pnl":round(h["qty"]*px-h["cost_basis"]-h["entry_cost"]-h["qty"]*px*COST,2),
                           "gross_exit":round(h["qty"]*px,2),"exit_reason":"period_end"})
    if curve: curve[-1].update(equity=cash,cash=cash,holdings=0)
    eq=pd.DataFrame(curve); tr=pd.DataFrame(trades)
    peak=START_CAPITAL; maxdd=0
    for x in eq.equity:
        peak=max(peak,x); maxdd=max(maxdd,(peak-x)/peak)
    daily=eq.equity.pct_change().dropna()
    years=max((pd.Timestamp(dates[-1])-pd.Timestamp(dates[0])).days/365.25,0.1)
    cagr=((cash/START_CAPITAL)**(1/years)-1)*100 if cash>0 else -100
    gp=tr.loc[tr.pnl>0,"pnl"].sum() if not tr.empty else 0
    gl=abs(tr.loc[tr.pnl<0,"pnl"].sum()) if not tr.empty else 0
    eq["month"]=pd.to_datetime(eq.date).dt.to_period("M").astype(str)
    month_end=eq.groupby("month").equity.last()
    monthly_returns=month_end.pct_change().dropna()
    summary={"period":f"{start} to {end}","starting_capital":START_CAPITAL,"ending_capital":round(cash,2),
             "net_profit":round(cash-START_CAPITAL,2),"CAGR_pct":round(cagr,2),
             "max_drawdown_pct":round(maxdd*100,2),"daily_sharpe_annualized":round(float(daily.mean()/daily.std()*np.sqrt(252)),3) if daily.std()>0 else None,
             "closed_months":int(len(monthly_returns)),"positive_months":int((monthly_returns>0).sum()),
             "monthly_win_rate_pct":round(float((monthly_returns>0).mean()*100),2) if len(monthly_returns) else 0,
             "best_month_pct":round(float(monthly_returns.max()*100),2) if len(monthly_returns) else None,
             "worst_month_pct":round(float(monthly_returns.min()*100),2) if len(monthly_returns) else None,
             "round_trips":int(len(tr)),"trade_profit_factor":round(float(gp/gl),3) if gl>0 else None,
             "holdings_max":N_HOLD,"drawdown_stop_pct":round(drawdown_stop*100,2),"drawdown_stop_triggers":stop_triggers,"rebalance":"monthly; first session; prior-month-end signals; equal weight",
             "momentum":"12-1 month (252-session lookback, skip latest 21 sessions); positive momentum and above 200 DMA",
             "market_filter":"NIFTY 500 above 200 DMA; otherwise cash","cost_per_side_pct":COST*100,
             "data_warning":"Current Nifty 500 constituents create survivorship bias; historical membership and delisting returns unavailable. Results are research, not a live record."}
    od=Path(out); od.mkdir(parents=True,exist_ok=True)
    eq.to_csv(od/"equity_curve.csv",index=False); tr.to_csv(od/"round_trips.csv",index=False)
    (od/"summary.json").write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary),flush=True); return summary

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--data-dir",default="nse-data"); ap.add_argument("--output",default="monthly_momentum_results")
    a=ap.parse_args()
    ap.add_argument("--stops", nargs="+", type=float, default=[0.10,0.12,0.15])
    a=ap.parse_args()
    windows=[("development","2020-01-01","2022-12-31"),("validation","2023-01-01","2024-12-31"),("holdout","2025-01-01","2025-12-31")]
    results=[]
    for stop in a.stops:
        for name,s,e in windows:
            r=run_period(a.data_dir,s,e,Path(a.output)/f"stop_{int(stop*100)}pct"/name,drawdown_stop=stop)
            r["window"]=name; results.append(r)
    pd.DataFrame(results).to_csv(Path(a.output)/"comparison.csv",index=False)
if __name__=="__main__": main()
