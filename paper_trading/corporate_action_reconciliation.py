"""Reconcile flagged historical OHLCV jumps with NSE-published corporate actions.

This is an evidence-enrichment step only: it never adjusts prices automatically.
"""
from __future__ import annotations
import argparse, json, time
from datetime import date
from pathlib import Path
import pandas as pd
import requests

API = "https://www.nseindia.com/api/corporates-corporateActions"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.nseindia.com/",
}

def fetch_actions(start: date, end: date, session=None) -> list[dict]:
    s = session or requests.Session()
    # Establish NSE cookies before calling its JSON endpoint.
    landing = s.get("https://www.nseindia.com/", headers=HEADERS, timeout=30)
    landing.raise_for_status()
    records = []
    cursor = date(start.year, start.month, 1)
    while cursor <= end:
        month_end = date(cursor.year + (cursor.month == 12), 1 if cursor.month == 12 else cursor.month + 1, 1)
        last = min(end, date.fromordinal(month_end.toordinal() - 1))
        params = {"index": "equities", "from_date": cursor.strftime("%d-%m-%Y"),
                  "to_date": last.strftime("%d-%m-%Y")}
        response = s.get(API, params=params, headers=HEADERS, timeout=45)
        response.raise_for_status()
        payload = response.json()
        if isinstance(payload, list):
            records.extend(x for x in payload if isinstance(x, dict))
        elif isinstance(payload, dict):
            for key in ("data", "records", "result"):
                if isinstance(payload.get(key), list):
                    records.extend(x for x in payload[key] if isinstance(x, dict))
                    break
        time.sleep(0.35)
        cursor = month_end
    return records

def _norm_date(value):
    if not value or str(value).strip() in ("-", "None", "nan"):
        return pd.NaT
    return pd.to_datetime(value, errors="coerce", dayfirst=True)

def reconcile(flagged_csv: Path, actions_json: Path, output: Path) -> pd.DataFrame:
    flagged = pd.read_csv(flagged_csv)
    actions = json.loads(actions_json.read_text(encoding="utf-8"))
    ca = pd.DataFrame(actions)
    if ca.empty:
        ca = pd.DataFrame(columns=["symbol", "subject", "exDate", "isin"])
    for col in ("symbol", "subject", "exDate", "isin"):
        if col not in ca: ca[col] = ""
    flagged["date"] = pd.to_datetime(flagged["date"], errors="coerce").dt.normalize()
    flagged["symbol"] = flagged["symbol"].astype(str).str.upper().str.strip()
    ca["symbol"] = ca["symbol"].astype(str).str.upper().str.strip()
    ca["ex_date"] = pd.to_datetime(ca["exDate"].map(_norm_date), errors="coerce").dt.normalize()
    ca["subject"] = ca["subject"].fillna("").astype(str)
    ca["action_type"] = ca["subject"].str.lower().map(
        lambda x: "BONUS" if "bonus" in x else
                  "SPLIT" if ("split" in x or "sub-division" in x or "sub division" in x) else
                  "OTHER_CORPORATE_ACTION" if x else "UNCLASSIFIED")
    ca = ca.dropna(subset=["ex_date"])
    merged = flagged.merge(ca[["symbol","ex_date","subject","action_type","isin"]],
                           left_on=["symbol","date"], right_on=["symbol","ex_date"], how="left")
    merged["reconciliation"] = merged["action_type"].fillna("NO_EXACT_NSE_ACTION_MATCH")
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
    Path(a.actions).write_text(json.dumps(actions, ensure_ascii=False, indent=2), encoding="utf-8")
    result=reconcile(Path(a.flagged), Path(a.actions), Path(a.output))
    print(f"NSE corporate-action records: {len(actions)}")
    print(result["reconciliation"].value_counts(dropna=False).to_string())
    print("No OHLCV values were modified.")

if __name__ == "__main__":
    main()
