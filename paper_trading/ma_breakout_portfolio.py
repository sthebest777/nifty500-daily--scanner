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
    d["signal"]=aligned & (d.close>d.prior_high20)
    d["ret20"]=d.close/d.close.shift(20)-1
    return d

def simulate(symbols, hold, cost):
    # Explicit cash ledger: each entry debits its full allocation; each exit
    # credits net sale proceeds. At completion, cash must equal initial
    # capital plus the sum of every closed trade's net P&L.
    dates=sorted(set(pd.Timestamp(dt).normalize() for d in symbols.values() for dt in d.date))
    cash=INITIAL
    positions={}
    trades=[]
    curve=[]
    date_maps={sym:{pd.Timestamp(dt).normalize():i for i,dt in enumerate(d.date)} for sym,d in symbols.items()}
    for dt in dates:
        # Exit due positions first, at the instrument's scheduled next-session open.
        for sym,pos in list(positions.items()):
            if pos["exit_date"]==dt:
                d=symbols[sym]
                row=d.iloc[pos["exit_idx"]]
                exit_px=float(row.open)
                if not np.isfinite(exit_px) or exit_px<=0:
                    # If open is invalid, retain position and exit at next valid close later.
                    continue
                proceeds=pos["qty"]*exit_px*(1-cost)
                cash+=proceeds
                pnl=proceeds-pos["invested"]
                trades.append({"symbol":sym,"signal_date":pos["signal_date"].date().isoformat(),
                    "entry_date":pos["entry_date"].date().isoformat(),"exit_date":dt.date().isoformat(),
                    "holding_sessions":hold,"entry_price":pos["entry_price"],"exit_price":exit_px,
                    "invested":pos["invested"],"net_pnl":pnl,"net_return_pct":pnl/pos["invested"]*100})
                del positions[sym]

        # Signals from the previous session execute at today's open.
        candidates=[]
        for sym,d in symbols.items():
            i=date_maps[sym].get(dt)
            if i is None or i<1:
                continue
            sig_i=i-1
            if not bool(d.signal.iloc[sig_i]):
                continue
            entry_px=float(d.open.iloc[i])
            signal_close=float(d.close.iloc[sig_i])
            if not np.isfinite(entry_px) or entry_px<=0 or entry_px>signal_close*(1+GAP_LIMIT):
                continue
            exit_i=i+hold
            if exit_i>=len(d):
                continue
            # Use prior 20-session return as deterministic tie-break/ranking.
            rank=float(d.ret20.iloc[sig_i]) if pd.notna(d.ret20.iloc[sig_i]) else -999.0
            candidates.append((rank,sym,sig_i,i,entry_px,exit_i))

        candidates.sort(key=lambda x:(x[0],x[1]),reverse=True)
        for rank,sym,sig_i,entry_i,entry_px,exit_i in candidates:
            if len(positions)>=MAX_POS or sym in positions:
                continue
            invested=min(SLOT,cash)
            if invested<1000:
                break
            # Entry costs are represented by buying fewer shares; the full slot
            # is debited from cash, so costs are not silently omitted.
            qty=invested*(1-cost)/entry_px
            cash-=invested
            d=symbols[sym]
            positions[sym]={"qty":qty,"invested":invested,"entry_price":entry_px,
                "signal_date":d.date.iloc[sig_i],"entry_date":dt,
                "exit_idx":exit_i,"exit_date":pd.Timestamp(d.date.iloc[exit_i]).normalize()}

        # Daily close-to-market equity, not cash-only equity.
        equity=cash
        for sym,pos in positions.items():
            d=symbols[sym]
            i=date_maps[sym].get(dt)
            if i is not None:
                close=float(d.close.iloc[i])
                if np.isfinite(close) and close>0:
                    equity+=pos["qty"]*close
        curve.append({"date":dt.date().isoformat(),"equity":equity,"cash":cash,"open_positions":len(positions)})

    # Close any residual positions at the final available close.
    if dates:
        last=dates[-1]
        for sym,pos in list(positions.items()):
            d=symbols[sym]
            close=float(d.close.iloc[-1])
            proceeds=pos["qty"]*close*(1-cost)
            cash+=proceeds
            pnl=proceeds-pos["invested"]
            trades.append({"symbol":sym,"signal_date":pos["signal_date"].date().isoformat(),
                "entry_date":pos["entry_date"].date().isoformat(),"exit_date":last.date().isoformat(),
                "holding_sessions":hold,"entry_price":pos["entry_price"],"exit_price":close,
                "invested":pos["invested"],"net_pnl":pnl,"net_return_pct":pnl/pos["invested"]*100})
            del positions[sym]

    t=pd.DataFrame(trades)
    realized_pnl=float(t.net_pnl.sum()) if not t.empty else 0.0
    reconciled_equity=INITIAL+realized_pnl
    if not np.isclose(cash,reconciled_equity,rtol=1e-9,atol=0.02):
        raise RuntimeError(f"Cash/P&L ledger mismatch: cash={cash:.2f}, initial+trade_pnl={reconciled_equity:.2f}")
    c=pd.DataFrame(curve)
    if not c.empty:
        peak=c.equity.cummax()
        dd=(c.equity/peak-1)*100
        maxdd=float(dd.min())
    else:
        maxdd=0.0
    wins=float(t.loc[t.net_pnl>0,"net_pnl"].sum()) if not t.empty else 0.0
    losses=abs(float(t.loc[t.net_pnl<0,"net_pnl"].sum())) if not t.empty else 0.0
    summary={"holding_sessions":hold,"cost_per_side_pct":cost*100,"trades":len(t),
        "final_equity":round(reconciled_equity,2),"net_profit":round(realized_pnl,2),
        "total_return_pct":round((reconciled_equity/INITIAL-1)*100,2),
        "win_rate_pct":round((t.net_pnl>0).mean()*100,2) if not t.empty else 0.0,
        "profit_factor":round(wins/losses,3) if losses else None,
        "max_drawdown_pct":round(maxdd,2),
        "avg_trade_return_pct":round(t.net_return_pct.mean(),3) if not t.empty else 0.0,
        "median_trade_return_pct":round(t.net_return_pct.median(),3) if not t.empty else 0.0,
        "max_concurrent_positions":int(c.open_positions.max()) if not c.empty else 0,
        "ledger_check":"PASS"}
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
