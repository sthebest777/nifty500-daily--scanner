"""Portfolio backtest: Nifty 500 20-day closing breakout + 30/50/100/200 DMA alignment.
Paper-only. Entry next session open; time exit next-session open after 7 or 10 holding sessions.
₹1 lakh start, max 5 concurrent positions, ₹20,000 per position. No stop is implied by screenshot.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np
import pandas as pd

INITIAL=100000.0
SLOT=20000.0
MAX_POS=5
COSTS=[0.0015,0.0025]  # per side; stress includes higher charges/slippage
GAP_LIMIT=0.03

def load_symbol(path):
    d=pd.read_csv(path)
    d.columns=[str(c).strip().lower() for c in d.columns]
    aliases={"timestamp":"date","trading_date":"date","adj_close":"close","adj_open":"open"}
    d=d.rename(columns={k:v for k,v in aliases.items() if k in d.columns and v not in d.columns})
    required={"date","open","high","low","close","volume"}
    if not required.issubset(d.columns): return None
    d["date"]=pd.to_datetime(d.date,errors="coerce")
    for c in ["open","high","low","close","volume"]: d[c]=pd.to_numeric(d[c],errors="coerce")
    d=d.dropna(subset=list(required)).sort_values("date").drop_duplicates("date").reset_index(drop=True)
    if len(d)<220: return None
    for n in [30,50,100,200]: d[f"sma{n}"]=d.close.rolling(n).mean()
    d["prior_high20"]=d.high.shift(1).rolling(20).max()
    aligned=(d.close>=d.sma30)&(d.close>=d.sma50)&(d.close>=d.sma100)&(d.close>=d.sma200)
    # Only first day in a fresh alignment run can generate a signal.
    d["aligned"]=aligned
    d["signal"]=aligned & ~aligned.shift(1,fill_value=False) & (d.close>d.prior_high20)
    d["ret20"]=d.close/d.close.shift(20)-1
    return d

def simulate(symbols, hold, cost):
    dates=sorted(set(dt for d in symbols.values() for dt in d.date))
    by_date={}
    for sym,d in symbols.items():
        for i,row in d.iterrows():
            dt=row.date
            by_date.setdefault(dt,[]).append((sym,i,row))
    cash=INITIAL; positions={}; trades=[]; curve=[]
    for dt in dates:
        todays=by_date.get(dt,[])
        # Process scheduled exits at today's open.
        for sym,pos in list(positions.items()):
            d=symbols[sym]; idx=pos["exit_idx"]
            if idx==pos["idx_today"] if "idx_today" in pos else False: pass
            if pos["exit_date"]==dt:
                row=d.iloc[idx]; exit_px=float(row.open)
                if not np.isfinite(exit_px) or exit_px<=0: continue
                proceeds=pos["qty"]*exit_px*(1-cost)
                cash+=proceeds
                pnl=proceeds-pos["invested"]
                trades.append({"symbol":sym,"signal_date":pos["signal_date"].date().isoformat(),
                    "entry_date":pos["entry_date"].date().isoformat(),"exit_date":dt.date().isoformat(),
                    "holding_sessions":hold,"entry_price":pos["entry_price"],"exit_price":exit_px,
                    "invested":pos["invested"],"net_pnl":pnl,"net_return_pct":pnl/pos["invested"]*100})
                del positions[sym]
        # New entries: only next session after signal close; rank by 20d return.
        candidates=[]
        for sym,i,row in todays:
            d=symbols[sym]
            if bool(row.signal) and i+1<len(d):
                entry_date=d.date.iloc[i+1]
                if entry_date==dt: continue
                # candidate enters only on the date after signal; locate today's prior signal.
            # Entry candidates are built from signal rows on previous market date below.
        # Precomputed next-open entries are collected across symbols by entry date.
        for sym,d in symbols.items():
            # Index lookup is cheap for each date; only signals whose next row is today's date.
            # Restrict to rows around today's index.
            loc=d.index[d.date==dt]
            if len(loc)==0: continue
            i=int(loc[0])-1
            if i>=0 and bool(d.signal.iloc[i]):
                sig=d.iloc[i]; op=float(d.open.iloc[i+1])
                if np.isfinite(op) and op>0 and op<=float(sig.close)*(1+GAP_LIMIT):
                    candidates.append((float(sig.ret20) if pd.notna(sig.ret20) else -999,sym,i,op,d.iloc[i+1]))
        candidates.sort(reverse=True)
        for rank,sym,sig_i,entry,entryrow in candidates:
            if len(positions)>=MAX_POS or cash<1: break
            if sym in positions: continue
            invested=min(SLOT,cash/(1+cost))
            if invested<1000: continue
            qty=invested*(1-cost)/entry
            cash-=invested
            d=symbols[sym]; exit_i=int(d.index[d.date==dt][0])+hold
            if exit_i>=len(d): continue
            positions[sym]={"qty":qty,"invested":invested,"entry_price":entry,
                "signal_date":d.date.iloc[sig_i],"entry_date":dt,"exit_idx":exit_i,
                "exit_date":d.date.iloc[exit_i],"idx_today":int(d.index[d.date==dt][0])}
        # Mark open positions to close; cash + market value.
        equity=cash
        for sym,pos in positions.items():
            d=symbols[sym]; loc=d.index[d.date==dt]
            if len(loc):
                close=float(d.close.iloc[int(loc[0])])
                equity+=pos["qty"]*close
        curve.append({"date":dt.date().isoformat(),"equity":equity,"cash":cash,"open_positions":len(positions)})
    # Liquidate any remaining positions at final available close for end equity.
    if dates:
        last=dates[-1]
        for sym,pos in list(positions.items()):
            d=symbols[sym]; close=float(d.close.iloc[-1])
            proceeds=pos["qty"]*close*(1-cost); cash+=proceeds
            pnl=proceeds-pos["invested"]
            trades.append({"symbol":sym,"signal_date":pos["signal_date"].date().isoformat(),
                "entry_date":pos["entry_date"].date().isoformat(),"exit_date":last.date().isoformat(),
                "holding_sessions":hold,"entry_price":pos["entry_price"],"exit_price":close,
                "invested":pos["invested"],"net_pnl":pnl,"net_return_pct":pnl/pos["invested"]*100})
        positions.clear()
    c=pd.DataFrame(curve)
    if not c.empty:
        peak=c.equity.cummax()
        dd=(c.equity/peak-1)*100
        maxdd=float(dd.min())
    else: maxdd=0.0
    t=pd.DataFrame(trades)
    wins=t[t.net_pnl>0].net_pnl.sum() if not t.empty else 0
    losses=abs(t[t.net_pnl<0].net_pnl.sum()) if not t.empty else 0
    summary={"holding_sessions":hold,"cost_per_side_pct":cost*100,"trades":len(t),
        "final_equity":round(cash,2),"net_profit":round(cash-INITIAL,2),
        "total_return_pct":round((cash/INITIAL-1)*100,2),
        "win_rate_pct":round((t.net_pnl>0).mean()*100,2) if not t.empty else 0,
        "profit_factor":round(wins/losses,3) if losses else None,
        "max_drawdown_pct":round(maxdd,2),
        "avg_trade_return_pct":round(t.net_return_pct.mean(),3) if not t.empty else 0,
        "median_trade_return_pct":round(t.net_return_pct.median(),3) if not t.empty else 0,
        "max_concurrent_positions":int(c.open_positions.max()) if not c.empty else 0}
    return summary,t,c

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--data-dir",default="nse-data/ohlcv")
    ap.add_argument("--out",default="ma_breakout_portfolio_results")
    a=ap.parse_args()
    symbols={}
    for p in sorted(Path(a.data_dir).glob("*.csv")):
        try: d=load_symbol(p)
        except Exception: continue
        if d is not None and d.signal.any(): symbols[p.stem]=d
    out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    all_s=[]; all_t=[]; all_c=[]
    for hold in [7,10]:
        for cost in COSTS:
            s,t,c=simulate(symbols,hold,cost)
            all_s.append(s)
            if not t.empty: t=t.assign(holding_sessions=hold,cost_per_side_pct=cost*100); all_t.append(t)
            if not c.empty: c=c.assign(holding_sessions=hold,cost_per_side_pct=cost*100); all_c.append(c)
    (out/"summary.json").write_text(json.dumps({"strategy":"daily close > prior 20-session high AND close >= SMA30/SMA50/SMA100/SMA200; first day of fresh alignment only; next-open entry; skip >3% opening gap; time exit at next open after 7/10 sessions","universe_files":len(list(Path(a.data_dir).glob("*.csv"))),"symbols_with_signals":len(symbols),"start_date":min((d.date.min() for d in symbols.values()),default=pd.Timestamp("1900-01-01")).date().isoformat(),"end_date":max((d.date.max() for d in symbols.values()),default=pd.Timestamp("1900-01-01")).date().isoformat(),"results":all_s,"caveats":["Current constituent set may create survivorship bias.","Portfolio simulation is long-only, fixed ₹20,000 slot, max five positions; unused cash remains idle.","Costs are modeled as 0.15% and 0.25% per side; not exact broker tax schedule.","No stop-loss is defined by the screenshot; results are time-exit only.","Data adjustment quality inherits upstream split/bonus artifact limitations."]},indent=2))
    if all_t: pd.concat(all_t).to_csv(out/"trades.csv",index=False)
    if all_c: pd.concat(all_c).to_csv(out/"equity_curve.csv",index=False)
    print((out/"summary.json").read_text())
if __name__=="__main__": main()
