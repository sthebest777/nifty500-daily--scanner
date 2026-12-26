"""Audit NSE daily OHLCV files before swing backtests.

This tool flags suspicious rows; it never silently adjusts prices or deletes data.
Run: python paper_trading/data_quality_audit.py --data-dir nse-data --output nse-data/audit
"""
from __future__ import annotations

import argparse
from pathlib import Path
import pandas as pd

REQUIRED = {"date", "open", "high", "low", "close", "volume"}


def audit_file(path: Path, extreme_return: float = 0.25) -> tuple[dict, pd.DataFrame]:
    raw = pd.read_csv(path)
    raw.columns = [str(c).strip().lower() for c in raw.columns]
    missing = sorted(REQUIRED - set(raw.columns))
    if missing:
        return {"symbol": path.stem.upper(), "rows": len(raw), "status": "INVALID_SCHEMA",
                "issues": "missing_columns:" + ",".join(missing)}, pd.DataFrame()
    df = raw.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.normalize()
    for c in REQUIRED - {"date"}:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    issues = []
    bad = pd.Series(False, index=df.index)
    def flag(mask: pd.Series, label: str):
        nonlocal bad
        mask = mask.fillna(True)
        if mask.any():
            issues.append(f"{label}:{int(mask.sum())}")
            bad |= mask
    flag(df["date"].isna(), "invalid_date")
    flag(df[list(REQUIRED - {"date"})].isna().any(axis=1), "nonnumeric_or_missing")
    flag((df[["open", "high", "low", "close"]] <= 0).any(axis=1), "nonpositive_price")
    flag(df["volume"] < 0, "negative_volume")
    flag(df["high"] < df[["open", "low", "close"]].max(axis=1), "high_below_ohlc")
    flag(df["low"] > df[["open", "high", "close"]].min(axis=1), "low_above_ohlc")
    flag(df["date"].duplicated(keep=False), "duplicate_date")
    df = df.sort_values("date")
    prev_close = df["close"].shift(1)
    ret = df["close"] / prev_close - 1
    gap = df["open"] / prev_close - 1
    extreme = ret.abs() > extreme_return
    gap_extreme = gap.abs() > extreme_return
    flag(extreme, "extreme_close_return_review_corporate_action_or_data")
    flag(gap_extreme, "extreme_open_gap_review")
    findings = df.loc[bad].copy()
    findings.insert(0, "symbol", path.stem.upper())
    findings["prev_close"] = prev_close.loc[findings.index]
    findings["close_return_pct"] = (ret.loc[findings.index] * 100).round(2)
    findings["open_gap_pct"] = (gap.loc[findings.index] * 100).round(2)
    status = "REVIEW_REQUIRED" if issues else "PASS"
    summary = {
        "symbol": path.stem.upper(), "rows": len(df),
        "first_date": df["date"].min().date().isoformat() if df["date"].notna().any() else "",
        "last_date": df["date"].max().date().isoformat() if df["date"].notna().any() else "",
        "flagged_rows": int(bad.sum()), "status": status,
        "issues": ";".join(issues),
    }
    return summary, findings


def run_audit(data_dir: Path, output_dir: Path) -> pd.DataFrame:
    files = sorted((data_dir / "ohlcv").glob("*.csv"))
    if not files:
        raise ValueError(f"No OHLCV CSV files found under {data_dir / 'ohlcv'}")
    output_dir.mkdir(parents=True, exist_ok=True)
    summaries, findings = [], []
    for path in files:
        summary, flagged = audit_file(path)
        summaries.append(summary)
        if not flagged.empty:
            findings.append(flagged)
    report = pd.DataFrame(summaries)
    report.to_csv(output_dir / "symbol_audit_summary.csv", index=False)
    (pd.concat(findings, ignore_index=True) if findings else
     pd.DataFrame(columns=["symbol", "date", "close_return_pct", "open_gap_pct"])
     ).to_csv(output_dir / "flagged_rows.csv", index=False)
    report["status"].value_counts().rename_axis("status").to_csv(output_dir / "audit_status_counts.csv")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default="nse-data")
    parser.add_argument("--output", default="nse-data/audit")
    args = parser.parse_args()
    result = run_audit(Path(args.data_dir), Path(args.output))
    print(result["status"].value_counts().to_string())
    print(f"Symbols audited: {len(result)}; flagged symbols: {(result.status != 'PASS').sum()}")


if __name__ == "__main__":
    main()
