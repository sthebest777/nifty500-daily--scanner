"""Locked 2026 forward validation for the preselected Nifty 500 swing variant.

No parameter search is performed here. 2019-2025 is indicator warm-up only;
performance is measured on 2026 sessions. Simulation only; no broker access.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import pandas as pd
from . import backtest_engine as engine
from . import breakout_strategy as strategy

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", default="nse-data")
    p.add_argument("--output-dir", default="forward_validation_2026")
    p.add_argument("--start", default="2026-01-01")
    p.add_argument("--end", default="2026-12-27")
    a = p.parse_args()
    root = Path(a.data_dir)
    benchmark_path = root / "benchmark" / "NIFTY500.csv"
    files = sorted((root / "ohlcv").glob("*.csv"))
    if len(files) < 400:
        raise SystemExit(f"Insufficient symbol files: {len(files)} (need >=400)")
    benchmark = pd.read_csv(benchmark_path)
    benchmark["date"] = pd.to_datetime(benchmark["date"]).dt.normalize()
    last_benchmark = benchmark["date"].max()
    if last_benchmark < pd.Timestamp(a.start):
        raise SystemExit("Benchmark has no 2026 forward-test observations.")
    # Verify broad data coverage and record actual end dates before simulation.
    symbol_last_dates = []
    for path in files:
        frame = pd.read_csv(path, usecols=["date"])
        dates = pd.to_datetime(frame["date"], errors="coerce").dropna()
        if not dates.empty:
            symbol_last_dates.append(dates.max())
    coverage = {
        "symbols": len(files),
        "benchmark_rows": len(benchmark),
        "benchmark_first_date": benchmark["date"].min().date().isoformat(),
        "benchmark_last_date": last_benchmark.date().isoformat(),
        "symbols_with_data": len(symbol_last_dates),
        "latest_symbol_date_median": pd.Series(symbol_last_dates).median().date().isoformat(),
        "latest_symbol_date_min": min(symbol_last_dates).date().isoformat(),
        "latest_symbol_date_max": max(symbol_last_dates).date().isoformat(),
        "requested_forward_start": a.start,
        "requested_forward_end": a.end,
        "universe_warning": "Uses current Nifty 500 constituents for historical data; survivorship bias remains.",
        "corporate_action_warning": "Only split/bonus actions present in the reconciliation artifact are adjusted; other corporate actions remain untreated.",
        "fundamental_warning": "No point-in-time fundamentals are supplied; fundamental score is zero.",
    }
    original = (strategy.MIN_VOLUME_RATIO, strategy.RSI_MIN, strategy.RSI_MAX,
                strategy.ESTIMATED_COST_RATE)
    try:
        # Frozen choice from 2024-25 validation; do not retune on 2026.
        strategy.MIN_VOLUME_RATIO = 1.8
        strategy.RSI_MIN = 55
        strategy.RSI_MAX = 70
        strategy.ESTIMATED_COST_RATE = 0.0015
        result = engine.run_backtest(
            root, benchmark_path, initial_capital=100_000.0,
            start_date=a.start, end_date=a.end)
    finally:
        (strategy.MIN_VOLUME_RATIO, strategy.RSI_MIN, strategy.RSI_MAX,
         strategy.ESTIMATED_COST_RATE) = original
    out = Path(a.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    trades = pd.DataFrame(result["trades"])
    equity = pd.DataFrame(result["equity_curve"])
    if not trades.empty:
        trades["exit_date"] = pd.to_datetime(trades["exit_date"])
        trades["exit_month"] = trades["exit_date"].dt.to_period("M").astype(str)
        monthly = trades.groupby("exit_month", as_index=False).agg(
            trades=("pnl", "count"), net_pnl=("pnl", "sum"),
            winning_trades=("pnl", lambda s: int((s > 0).sum())),
            losing_trades=("pnl", lambda s: int((s < 0).sum())))
        monthly["net_pnl"] = monthly["net_pnl"].round(2)
        monthly.to_csv(out / "monthly_pnl.csv", index=False)
        trades.to_csv(out / "trades.csv", index=False)
    else:
        pd.DataFrame(columns=["exit_month","trades","net_pnl","winning_trades","losing_trades"]).to_csv(out / "monthly_pnl.csv", index=False)
        trades.to_csv(out / "trades.csv", index=False)
    equity.to_csv(out / "equity_curve.csv", index=False)
    summary = {
        "strategy": "frozen_volume_1.8_rsi55_70",
        "parameters_frozen_before_2026_test": True,
        "start_date": a.start, "end_date": a.end,
        "coverage": coverage,
        "summary": result["summary"],
        "monthly_profit_target_inr": 10000,
        "months_at_or_above_target": int((pd.read_csv(out / "monthly_pnl.csv")["net_pnl"] >= 10000).sum()),
        "monthly_pnl_mean": round(float(pd.read_csv(out / "monthly_pnl.csv")["net_pnl"].mean()), 2) if not trades.empty else 0.0,
        "monthly_pnl_positive_months": int((pd.read_csv(out / "monthly_pnl.csv")["net_pnl"] > 0).sum()) if not trades.empty else 0,
        "monthly_pnl_negative_months": int((pd.read_csv(out / "monthly_pnl.csv")["net_pnl"] < 0).sum()) if not trades.empty else 0,
        "important": "This is a historical forward holdout simulation, not live forward paper trading. It does not guarantee future returns.",
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    (out / "coverage.json").write_text(json.dumps(coverage, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2, default=str))

if __name__ == "__main__":
    main()

# Trigger workflow registration after adding the dedicated Actions workflow.
