"""Build a separate split/bonus-adjusted OHLCV dataset.

Raw files are never edited. Demergers, rights, mergers and other actions are
left untouched pending event-specific valuation factors.
"""
from __future__ import annotations
import argparse, json, math
from pathlib import Path
import pandas as pd

def action_price_factor(action: dict) -> float | None:
    kind=str(action.get("type","")).lower()
    if kind=="split":
        a,b=action.get("face_value_from"),action.get("face_value_to")
        if pd.isna(a) or pd.isna(b) or float(a)<=0 or float(b)<=0: return None
        return float(b)/float(a)
    if kind=="bonus":
        n,d=action.get("ratio_num"),action.get("ratio_den")
        if pd.isna(n) or pd.isna(d) or float(n)<0 or float(d)<=0: return None
        return float(d)/(float(d)+float(n))
    return None

def build_adjusted(input_dir: Path, actions_path: Path, output_dir: Path, event_report: Path) -> dict:
    actions=json.loads(actions_path.read_text(encoding="utf-8"))
    by_symbol={}
    for a in actions:
        if str(a.get("exchange","NSE")).upper()!="NSE": continue
        factor=action_price_factor(a)
        if factor is None: continue
        by_symbol.setdefault(str(a["symbol"]).upper(),[]).append((pd.Timestamp(a["ex_date"]),factor,a))
    output_dir.mkdir(parents=True,exist_ok=True)
    events=[]; files=0; total_rows=0
    for source in sorted(input_dir.glob("*.csv")):
        symbol=source.stem.upper()
        df=pd.read_csv(source)
        if df.empty or "date" not in df.columns: continue
        df["date"]=pd.to_datetime(df["date"],errors="coerce")
        df=df.sort_values("date").reset_index(drop=True)
        factors=[1.0]*len(df)
        for ex_date,factor,action in by_symbol.get(symbol,[]):
            mask=df["date"]<ex_date
            factors=[v*factor if m else v for v,m in zip(factors,mask)]
            ex_rows=df[df["date"]==ex_date]
            prior=df[df["date"]<ex_date]
            if not ex_rows.empty and not prior.empty:
                row=ex_rows.iloc[0]
                prev_close=float(prior.iloc[-1]["close"])
                theoretical=prev_close*factor
                opening=float(row["open"])
                events.append({
                    "symbol":symbol,"ex_date":ex_date.date().isoformat(),"type":action.get("type"),
                    "raw_subject":action.get("raw_subject"),"factor":factor,
                    "ratio_num":action.get("ratio_num"),"ratio_den":action.get("ratio_den"),
                    "face_value_from":action.get("face_value_from"),"face_value_to":action.get("face_value_to"),
                    "previous_raw_close":prev_close,"ex_date_open_raw":opening,
                    "theoretical_open_after_action":theoretical,
                    "residual_open_gap_pct":(opening/theoretical-1)*100 if theoretical else None,
                    "adjustment":"Applied to all rows strictly before ex-date; not applied to ex-date row"
                })
        factor_series=pd.Series(factors,dtype="float64")
        for col in ("open","high","low","close"):
            if col in df: df[col]=pd.to_numeric(df[col],errors="coerce")*factor_series
        if "volume" in df:
            df["volume"]=pd.to_numeric(df["volume"],errors="coerce")/factor_series
        df["date"]=df["date"].dt.strftime("%Y-%m-%d")
        df.to_csv(output_dir/source.name,index=False)
        files+=1; total_rows+=len(df)
    # Collapse simultaneous split + bonus actions into one combined factor per ex-date.
    if events:
        raw_events=pd.DataFrame(events)
        combined=[]
        for (sym,ex_date), group in raw_events.groupby(["symbol","ex_date"], sort=True):
            row=group.iloc[0].to_dict()
            combined_factor=float(group["factor"].prod())
            row["factor"]=combined_factor
            row["type"]=" + ".join(sorted(set(group["type"].astype(str))))
            row["raw_subject"]=" | ".join(group["raw_subject"].dropna().astype(str).unique())
            row["action_count"]=len(group)
            theoretical=float(row["previous_raw_close"])*combined_factor
            row["theoretical_open_after_action"]=theoretical
            row["residual_open_gap_pct"]=(float(row["ex_date_open_raw"])/theoretical-1)*100 if theoretical else None
            combined.append(row)
        events=combined
    pd.DataFrame(events).to_csv(event_report,index=False)
    return {"files":files,"rows":total_rows,"adjusted_events":len(events),"event_report":str(event_report)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input",default="raw_data/ohlcv")
    p.add_argument("--actions",default="corporate_actions.json")
    p.add_argument("--output",default="adjusted_ohlcv")
    p.add_argument("--events",default="adjustment_event_diagnostics.csv")
    a=p.parse_args()
    print(json.dumps(build_adjusted(Path(a.input),Path(a.actions),Path(a.output),Path(a.events)),indent=2))
if __name__=="__main__": main()
