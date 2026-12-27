"""Independent cross-sectional smart-momentum swing research engine.

Uses only completed daily bars for signals and next-session opens for entries.
Research only: current constituents cause survivorship bias; raw bhavcopy prices
may contain corporate-action discontinuities.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np
import pandas as pd

CAPITAL = 100_000.0
RISK_PER_TRADE = 750.0  # growth/moderate profile: 0.75% of ₹1 lakh
MAX_ALLOCATION = 20_000.0
MAX_POSITIONS = 5
COST_PER_SIDE = 0.0015  # conservative placeholder; replace with exact broker/tax schedule
GAP_LIMIT = 0.025
MAX_HOLD = 20


def load_frame(path):
    d = pd.read_csv(path)
    d.columns = [str(c).strip().lower() for c in d.columns]
    required = {"date","open","high","low","close","volume"}
    if not required.issubset(d.columns):
        raise ValueError(f"{path}: missing {sorted(required-set(d.columns))}")
    d["date"] = pd.to_datetime(d.date).dt.normalize()
    for c in required-{"date"}: d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d.dropna(subset=list(required)).sort_values("date").drop_duplicates("date")
    return d.reset_index(drop=True)


def features(raw, bench):
    d=raw.copy()
    c=d.close
    d["ema20"]=c.ewm(span=20,adjust=False).mean()
    d["sma50"]=c.rolling(50).mean()
    d["sma200"]=c.rolling(200).mean()
    prev=c.shift(1)
    tr=pd.concat([d.high-d.low,(d.high-prev).abs(),(d.low-prev).abs()],axis=1).max(axis=1)
    d["atr14"]=tr.rolling(14).mean()
    d["vol20"]=d.volume.shift(1).rolling(20).mean()
    d["value20"]=(d.close*d.volume).shift(1).rolling(20).mean()
    d["prior_high20"]=d.high.shift(1).rolling(20).max()
    d["ret63"]=c.shift(5)/c.shift(68)-1
    d["ret126"]=c.shift(5)/c.shift(131)-1
    d["volatility20"]=c.pct_change().rolling(20).std()*np.sqrt(20)
    # Benchmark relative strength uses 63 benchmark sessions, not 63 stock rows.
    bench_ret63 = bench.pct_change(63)
    d["rs63"] = d.ret63 - bench_ret63.reindex(pd.DatetimeIndex(d.date)).to_numpy()
    # A pullback touched EMA during one of the preceding five completed sessions.
    touch=((d.low.shift(1)<=d.ema20.shift(1)*1.01)&(d.low.shift(1)>=d.sma50.shift(1)*0.97))
    for lag in range(2,6):
        touch |= ((d.low.shift(lag)<=d.ema20.shift(lag)*1.01)&(d.low.shift(lag)>=d.sma50.shift(lag)*0.97))
    d["pullback_touch"]=touch
    d["range_position"]=(d.close-d.low)/(d.high-d.low).replace(0,np.nan)
    d["volume_ratio"]=d.volume/d.vol20.replace(0,np.nan)
    return d


def prepare(data_dir, benchmark_path):
    b=load_frame(Path(benchmark_path)).set_index("date")
    b["sma50"]=b.close.rolling(50).mean(); b["sma200"]=b.close.rolling(200).mean()
    bench_close=b.close
    frames={}
    for p in sorted((Path(data_dir)/"ohlcv").glob("*.csv")):
        raw=load_frame(p)
        f=features(raw,bench_close).set_index("date",drop=False)
        f["symbol"]=p.stem.upper()
        frames[p.stem.upper()]=f
    panel=pd.concat([f.reset_index(drop=True) for f in frames.values()],ignore_index=True)
    panel["momentum_raw"]=0.5*panel.ret63+0.5*panel.ret126
    panel["momentum_score"]=panel.momentum_raw/panel.volatility20.replace(0,np.nan)
    panel["momentum_pct"]=panel.groupby("date").momentum_score.rank(pct=True)
    return frames,b,panel


def make_signals(frames, benchmark, panel, setup="both", top_pct=0.30):
    bydate={d:g.set_index("symbol") for d,g in panel.groupby("date")}
    pending={}
    for date, group in bydate.items():
        if date not in benchmark.index: continue
        br=benchmark.loc[date]
        if pd.isna(br.sma200) or br.close<=br.sma200: continue
        cautious=(br.close<=br.sma50) or (br.sma50<=br.sma200)
        picks=[]
        for sym,row in group.iterrows():
            vals=["momentum_pct","rs63","value20","ema20","sma50","sma200","atr14","volume_ratio","prior_high20"]
            if any(pd.isna(row.get(x)) for x in vals): continue
            if row.value20<50_000_000 or row.rs63<=0 or row.momentum_pct<1-top_pct: continue
            trend=row.close>row.ema20 and row.close>row.sma50>row.sma200
            breakout=trend and row.close>row.prior_high20 and row.volume_ratio>=1.8
            reclaim=trend and bool(row.pullback_touch) and row.close>row.ema20 and row.range_position>=0.60 and row.volume_ratio>=1.2
            family="breakout" if breakout else ("pullback" if reclaim else "")
            if not family or (setup!="both" and setup!=family): continue
            stop=max(float(row.ema20),float(row.close-2*row.atr14))
            distance=(float(row.close)-stop)/float(row.close)
            if not 0.02<=distance<=0.07: continue
            score=float(row.momentum_pct*50+min(row.volume_ratio,3)*10+min(row.rs63,0.5)*40)
            if cautious: score-=10
            picks.append({"symbol":sym,"score":score,"signal_close":float(row.close),"stop":stop,"family":family})
        if picks: pending[date]=sorted(picks,key=lambda x:(-x["score"],x["symbol"]))
    return pending


def run(data_dir, benchmark_path, start, end, setup="both", top_pct=.30, target_r=2.0, output=None):
    frames,bench,panel=prepare(data_dir,benchmark_path)
    signals=make_signals(frames,bench,panel,setup,top_pct)
    dates=[d for d in bench.index if pd.Timestamp(start)<=d<=pd.Timestamp(end)]
    if not dates: raise ValueError("No benchmark sessions in requested period")
    cash=CAPITAL; positions={}; trades=[]; curve=[]; pending=[]
    for date in dates:
        # Exits first; conservative stop wins if stop and target hit same day.
        for sym in list(positions):
            p=positions[sym]; f=frames[sym]
            if date not in f.index: continue
            bar=f.loc[date]; p["age"]+=1
            if bar.low<=p["stop"]:
                fill=min(float(bar.open),p["stop"]); reason="stop"
            elif bar.high>=p["target"]:
                fill=p["target"]; reason="target"
            elif p["age"]>=MAX_HOLD:
                fill=float(bar.close); reason="time"
            else: continue
            gross=p["qty"]*fill; fee=gross*COST_PER_SIDE
            pnl=gross-fee-p["entry_value"]-p["entry_value"]*COST_PER_SIDE
            cash+=gross-fee
            trades.append({"symbol":sym,"family":p["family"],"entry_date":str(p["entry_date"].date()),"exit_date":str(date.date()),"qty":p["qty"],"entry":p["entry"],"exit":round(fill,2),"pnl":round(pnl,2),"reason":reason,"age":p["age"]})
            del positions[sym]
        # Next-open entries for signals from previous session.
        for sig in sorted(pending,key=lambda x:-x["score"]):
            sym=sig["symbol"]
            if sym in positions or len(positions)>=MAX_POSITIONS or sym not in frames or date not in frames[sym].index: continue
            bar=frames[sym].loc[date]; entry=float(bar.open)
            if entry<=0 or entry>sig["signal_close"]*(1+GAP_LIMIT): continue
            # Standardized exits: fixed -5% stop and +10% target from actual entry.
            fixed_stop=entry*0.95
            risk_per_share=entry-fixed_stop
            qty=min(int(RISK_PER_TRADE/risk_per_share),int(MAX_ALLOCATION/entry),int(cash/(entry*(1+COST_PER_SIDE))))
            if qty<=0: continue
            value=qty*entry; cash-=value*(1+COST_PER_SIDE)
            positions[sym]={"qty":qty,"entry":entry,"entry_value":value,"stop":fixed_stop,"target":entry*1.10,"age":0,"entry_date":date,"family":sig["family"]}
        pending=[]
        # Today's close creates signals for next session only.
        if date in signals: pending=signals[date]
        mv=sum(p["qty"]*(float(frames[s].loc[date].close) if date in frames[s].index else p["entry"]) for s,p in positions.items())
        curve.append({"date":str(date.date()),"equity":cash+mv,"cash":cash,"open_positions":len(positions)})
    # Liquidate using last in-window bar only.
    for sym,p in list(positions.items()):
        f=frames[sym]; eligible=f[f.date<=dates[-1]]
        if eligible.empty: continue
        bar=eligible.iloc[-1]; fill=float(bar.close); gross=p["qty"]*fill; fee=gross*COST_PER_SIDE
        pnl=gross-fee-p["entry_value"]*(1+COST_PER_SIDE); cash+=gross-fee
        trades.append({"symbol":sym,"family":p["family"],"entry_date":str(p["entry_date"].date()),"exit_date":str(bar.date.date()),"qty":p["qty"],"entry":p["entry"],"exit":round(fill,2),"pnl":round(pnl,2),"reason":"end","age":p["age"]})
    if curve: curve[-1].update(cash=cash,equity=cash,open_positions=0)
    pnls=[t["pnl"] for t in trades]; wins=sum(x for x in pnls if x>0); losses=abs(sum(x for x in pnls if x<0))
    peak=CAPITAL; dd=0
    for pt in curve:
        peak=max(peak,pt["equity"]); dd=max(dd,(peak-pt["equity"])/peak if peak else 0)
    summary={"period":f"{start} to {end}","setup":setup,"top_pct":top_pct,"fixed_stop_pct":5.0,"fixed_target_pct":10.0,"initial_capital":CAPITAL,"final_equity":round(cash,2),"net_profit":round(cash-CAPITAL,2),"trades":len(trades),"win_rate_pct":round(100*sum(x>0 for x in pnls)/len(pnls),2) if pnls else 0,"profit_factor":round(wins/losses,3) if losses else None,"max_drawdown_pct":round(dd*100,2),"avg_trade_pnl":round(float(np.mean(pnls)),2) if pnls else 0,"cost_per_side":COST_PER_SIDE,"warning":"Current constituent universe and unadjusted bhavcopy prices; survivorship/corporate-action bias remain. Cost is a conservative proxy, not exact broker charges."}
    if output:
        out=Path(output); out.mkdir(parents=True,exist_ok=True)
        pd.DataFrame(trades).to_csv(out/"trades.csv",index=False); pd.DataFrame(curve).to_csv(out/"equity_curve.csv",index=False)
        (out/"summary.json").write_text(json.dumps(summary,indent=2))
    return summary


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--data-dir",default="nse-data"); ap.add_argument("--benchmark",default="nse-data/benchmark/NIFTY500.csv")
    ap.add_argument("--output",default="smart_momentum_results")
    a=ap.parse_args(); results=[]
    periods=[("development","2019-10-01","2023-12-31"),("validation","2024-01-01","2025-12-31")]
    for period,start,end in periods:
        for setup in ("breakout","pullback","both"):
            for top in (.20,.30,.40):
                name=f"{period}_{setup}_top{int(top*100)}_fixed10_5"
                result=run(a.data_dir,a.benchmark,start,end,setup,top,2.0,Path(a.output)/name)
                result["period_name"]=period; results.append(result)
                print(json.dumps(result),flush=True)
    pd.DataFrame(results).to_csv(Path(a.output)/"comparison.csv",index=False)

if __name__=="__main__": main()
