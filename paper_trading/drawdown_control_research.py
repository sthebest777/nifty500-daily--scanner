"""Drawdown-control sizing and regime experiments on the fixed smart-momentum candidate.
No parameter selection on validation: candidate rules are frozen from prior research.
"""
from __future__ import annotations
import json
from pathlib import Path
import pandas as pd
from . import smart_momentum_backtest as m

def strict_signals(frames, benchmark, panel, setup="both", top_pct=.30):
    base = ORIGINAL(frames, benchmark, panel, setup, top_pct)
    allowed = set(benchmark.index[
        benchmark.close.gt(benchmark.sma50) & benchmark.sma50.gt(benchmark.sma200)
    ])
    return {d:p for d,p in base.items() if d in allowed}

ORIGINAL = m.make_signals

def main():
    out=Path("drawdown_control_results"); out.mkdir(exist_ok=True)
    rows=[]
    periods=[("development","2019-10-01","2023-12-31"),("validation","2024-01-01","2025-12-31")]
    variants=[
        ("baseline_risk_0.75pct",750.0,False),
        ("reduced_risk_0.50pct",500.0,False),
        ("reduced_risk_0.375pct",375.0,False),
        ("strict_regime_risk_0.50pct",500.0,True),
    ]
    for period,start,end in periods:
        for name,risk,strict in variants:
            m.RISK_PER_TRADE=risk
            m.make_signals=strict_signals if strict else ORIGINAL
            result=m.run("nse-data","nse-data/benchmark/NIFTY500.csv",start,end,
                         setup="both",top_pct=.30,target_r=2.5,
                         output=out/f"{period}_{name}")
            rows.append({"period":period,"variant":name,"risk_rupees":risk,**result})
            print(json.dumps(rows[-1]),flush=True)
    m.make_signals=ORIGINAL
    df=pd.DataFrame(rows); df.to_csv(out/"comparison.csv",index=False)
    (out/"comparison.json").write_text(json.dumps(rows,indent=2,default=str))
    print(df[["period","variant","final_equity","net_profit","trades","profit_factor","max_drawdown_pct"]].to_string(index=False),flush=True)

if __name__=="__main__": main()
