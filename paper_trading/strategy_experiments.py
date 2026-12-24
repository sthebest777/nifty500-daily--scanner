"""Controlled train/validation experiments for the NSE swing breakout strategy.

Runs a small predeclared parameter set on two separate date windows.
No parameters are selected using the validation period.
"""
from __future__ import annotations
import argparse
import json
import tempfile
from pathlib import Path
import pandas as pd
from . import backtest_engine as engine
from . import breakout_strategy as strategy

VARIANTS = [
    {"name":"baseline_vol15_rsi55_70_2R","volume":1.5,"rsi_min":55,"rsi_max":70,"target_r":2.0},
    {"name":"looser_volume12","volume":1.2,"rsi_min":55,"rsi_max":70,"target_r":2.0},
    {"name":"stricter_volume18","volume":1.8,"rsi_min":55,"rsi_max":70,"target_r":2.0},
    {"name":"wider_rsi50_70","volume":1.5,"rsi_min":50,"rsi_max":70,"target_r":2.0},
    {"name":"wider_rsi55_75","volume":1.5,"rsi_min":55,"rsi_max":75,"target_r":2.0},
    {"name":"target15R","volume":1.5,"rsi_min":55,"rsi_max":70,"target_r":1.5},
    {"name":"target25R","volume":1.5,"rsi_min":55,"rsi_max":70,"target_r":2.5},
]
WINDOWS = [
    {"name":"development_2019_2023","start":"2019-10-01","end":"2023-12-31"},
    {"name":"validation_2024_2025","start":"2024-01-01","end":"2025-12-31"},
]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--data-dir",default="nse-data")
    p.add_argument("--output-dir",default="strategy_experiment_results")
    a=p.parse_args()
    root=Path(a.data_dir)
    benchmark=pd.read_csv(root/"benchmark/NIFTY500.csv")
    benchmark["date"]=pd.to_datetime(benchmark["date"]).dt.normalize()
    rows=[]
    original_eval=strategy.evaluate_latest
    original=(strategy.MIN_VOLUME_RATIO,strategy.RSI_MIN,strategy.RSI_MAX,strategy.TARGET_R_MULTIPLE)
    try:
        with tempfile.TemporaryDirectory() as td:
            bench_path=Path(td)/"benchmark.csv"
            for window in WINDOWS:
                start=pd.Timestamp(window["start"])
                end=pd.Timestamp(window["end"])
                bench=benchmark.loc[benchmark["date"]<=end].copy()
                bench.to_csv(bench_path,index=False)
                def warmed_eval(history, benchmark_history, fundamentals, _start=start):
                    signal_date=pd.Timestamp(history.iloc[-1]["date"])
                    if signal_date < _start:
                        return {"signal":"NO_ACTION"}
                    return original_eval(history,benchmark_history,fundamentals)
                strategy.evaluate_latest=warmed_eval
                for v in VARIANTS:
                    strategy.MIN_VOLUME_RATIO=v["volume"]
                    strategy.RSI_MIN=v["rsi_min"]
                    strategy.RSI_MAX=v["rsi_max"]
                    strategy.TARGET_R_MULTIPLE=v["target_r"]
                    result=engine.run_backtest(root,bench_path,output_dir=None)
                    trades=pd.DataFrame(result["trades"])
                    if not trades.empty:
                        trades=trades[pd.to_datetime(trades["entry_date"])>=start]
                        trades=trades[pd.to_datetime(trades["entry_date"])<=end]
                    # The engine is prevented from opening positions before start; this is a fresh-window result.
                    summary=engine.calculate_metrics(trades.to_dict("records"),result["equity_curve"],strategy.CAPITAL)
                    rows.append({"window":window["name"],**v,**summary})
                    print(json.dumps(rows[-1],default=str))
    finally:
        strategy.evaluate_latest=original_eval
        strategy.MIN_VOLUME_RATIO,strategy.RSI_MIN,strategy.RSI_MAX,strategy.TARGET_R_MULTIPLE=original
    out=Path(a.output_dir); out.mkdir(parents=True,exist_ok=True)
    pd.DataFrame(rows).to_csv(out/"strategy_comparison.csv",index=False)
    (out/"strategy_comparison.json").write_text(json.dumps(rows,indent=2,default=str),encoding="utf-8")
    print("\nCompleted",len(rows),"window/variant tests.")

if __name__=="__main__":
    main()
