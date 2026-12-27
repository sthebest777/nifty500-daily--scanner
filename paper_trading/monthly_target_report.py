"""Monthly INR 10,000 target report from daily marked-to-market equity curves."""
import argparse
from pathlib import Path
import pandas as pd
TARGET=10000.0
def summarize(path,label):
    df=pd.read_csv(path)
    if not {"date","equity"}.issubset(df.columns): raise ValueError(f"{path}: missing date/equity")
    df["date"]=pd.to_datetime(df["date"]); df=df.sort_values("date").drop_duplicates("date",keep="last")
    monthly=df.set_index("date")["equity"].resample("ME").last().dropna()
    prior=monthly.shift(1)
    if len(prior): prior.iloc[0]=100000.0
    out=pd.DataFrame({"month":monthly.index.strftime("%Y-%m"),"month_end_equity":monthly.values,"monthly_net_pnl":(monthly-prior).values})
    out["target_inr"]=TARGET; out["target_hit"]=out.monthly_net_pnl>=TARGET; out["strategy"]=label
    return out
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--breakout",default="adjusted_breakout_results")
    p.add_argument("--momentum",default="adjusted_momentum_results")
    p.add_argument("--output",default="monthly_target_report")
    a=p.parse_args(); out=Path(a.output); out.mkdir(parents=True,exist_ok=True); rows=[]
    b=Path(a.breakout)/"equity_curve.csv"
    if b.exists(): rows.append(summarize(b,"portfolio_breakout"))
    m=Path(a.momentum)
    if m.exists():
        for f in sorted(m.glob("*/equity_curve.csv")): rows.append(summarize(f,f.parent.name))
    if not rows: raise SystemExit("No equity curves found; cannot create monthly report.")
    allm=pd.concat(rows,ignore_index=True); allm.to_csv(out/"monthly_pnl_by_strategy.csv",index=False)
    s=allm.groupby("strategy").agg(months=("month","count"),months_target_hit=("target_hit","sum"),average_monthly_pnl=("monthly_net_pnl","mean"),median_monthly_pnl=("monthly_net_pnl","median"),worst_month_pnl=("monthly_net_pnl","min"),best_month_pnl=("monthly_net_pnl","max")).reset_index()
    s["target_hit_rate_pct"]=(100*s.months_target_hit/s.months).round(2)
    s.to_csv(out/"monthly_target_summary.csv",index=False); print(s.to_string(index=False))
if __name__=="__main__": main()
