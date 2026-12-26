"""Reconcile flagged OHLCV jumps with a public NSE corporate-action mirror.

The mirror documents NSE official corporate-action feeds as its source. This
script enriches flagged dates only; it never modifies price data automatically.
"""
from __future__ import annotations
import argparse, io, json, time
from datetime import date
from pathlib import Path
import pandas as pd
import requests

HF_BASE = "https://huggingface.co/datasets/tejhq/indian-markets/resolve/f5d0294/actions/nse_{year}.parquet"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; research-data-audit/1.0)"}

def fetch_actions(start: date, end: date) -> list[dict]:
    session = requests.Session()
    records = []
    for year in range(start.year, end.year + 1):
        url = HF_BASE.format(year=year)
        response = session.get(url, headers=HEADERS, timeout=90)
        response.raise_for_status()
        frame = pd.read_parquet(io.BytesIO(response.content))
        if "exchange" in frame:
            frame = frame[frame["exchange"].astype(str).str.upper() == "NSE"]
        if "ex_date" in frame:
            dates = pd.to_datetime(frame["ex_date"], errors="coerce")
            frame = frame[(dates >= pd.Timestamp(start)) & (dates <= pd.Timestamp(end))]
        records.extend(frame.where(pd.notna(frame), None).to_dict(orient="records"))
        print(f"Loaded NSE actions {year}: {len(frame)}", flush=True)
        time.sleep(0.2)
    return records

def reconcile(flagged_csv: Path, actions_json: Path, output: Path) -> pd.DataFrame:
    flagged = pd.read_csv(flagged_csv)
    actions = json.loads(actions_json.read_text(encoding="utf-8"))
    ca = pd.DataFrame(actions)
    if ca.empty:
        ca = pd.DataFrame(columns=["symbol", "raw_subject", "ex_date", "type", "isin"])
    for col in ("symbol", "raw_subject", "ex_date", "type", "isin"):
        if col not in ca: ca[col] = ""
    flagged["date"] = pd.to_datetime(flagged["date"], errors="coerce").dt.normalize()
    flagged["symbol"] = flagged["symbol"].astype(str).str.upper().str.strip()
    ca["symbol"] = ca["symbol"].astype(str).str.upper().str.strip()
    ca["ex_date"] = pd.to_datetime(ca["ex_date"], errors="coerce").dt.normalize()
    ca["subject"] = ca["raw_subject"].fillna("").astype(str)
    ca["action_type"] = ca["type"].fillna("").astype(str).str.upper()
    ca.loc[ca["action_type"].isin(["", "NONE", "NAN"]), "action_type"] = "UNCLASSIFIED"
    merged = flagged.merge(ca[["symbol","ex_date","subject","action_type","isin"]],
                           left_on=["symbol","date"], right_on=["symbol","ex_date"], how="left")
    merged["reconciliation"] = merged["action_type"].fillna("NO_EXACT_ACTION_MATCH")
    merged["adjustment_status"] = "NOT_ADJUSTED_MANUAL_VERIFICATION_REQUIRED"
    output.parent.mkdir(parents=True, exist_ok=True)
    merged.to_csv(output, index=False)
    return merged

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--start", default="2019-01-01")
    p.add_argument("--end", default="2025-12-31")
    p.add_argument("--flagged", default="audit_results/flagged_rows.csv")
    p.add_argument("--actions", default="corporate_actions.json")
    p.add_argument("--output", default="corporate_action_reconciliation.csv")
    a=p.parse_args()
    actions=fetch_actions(date.fromisoformat(a.start), date.fromisoformat(a.end))
    Path(a.actions).write_text(json.dumps(actions, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    result=reconcile(Path(a.flagged), Path(a.actions), Path(a.output))
    print(f"Corporate-action records loaded: {len(actions)}")
    print(result["reconciliation"].value_counts(dropna=False).to_string())
    print("No OHLCV values were modified.")

if __name__ == "__main__": main()
