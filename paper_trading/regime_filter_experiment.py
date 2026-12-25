"""Compare the existing loose market gate with a strict trend-regime gate.

Runs the same fixed smart-momentum rules on the same dataset and dates.
Only signal eligibility changes: strict mode requires Nifty 500 close > SMA50 > SMA200.
Research-only; this is a single-factor robustness check, not a live strategy.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import pandas as pd
from . import smart_momentum_backtest as model


def strict_regime_signals(frames, benchmark, panel, setup="both", top_pct=0.30):
    signals = _original_make_signals(frames, benchmark, panel, setup, top_pct)
    allowed = benchmark.index[
        benchmark["close"].gt(benchmark["sma50"])
        & benchmark["sma50"].gt(benchmark["sma200"])
    ]
    allowed = set(allowed)
    return {day: picks for day, picks in signals.items() if day in allowed}


_original_make_signals = model.make_signals


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default="nse-data")
    parser.add_argument("--benchmark", default="nse-data/benchmark/NIFTY500.csv")
    parser.add_argument("--output", default="regime_filter_results")
    args = parser.parse_args()
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)

    rows = []
    # Keep the already selected candidate fixed; do not tune on validation.
    for period, start, end in (
        ("development", "2019-10-01", "2023-12-31"),
        ("validation", "2024-01-01", "2025-12-31"),
    ):
        model.make_signals = _original_make_signals
        base = model.run(args.data_dir, args.benchmark, start, end,
                         setup="both", top_pct=0.30, target_r=2.5,
                         output=out / f"{period}_loose")
        rows.append({"period": period, "regime": "loose_existing", **base})

        model.make_signals = strict_regime_signals
        strict = model.run(args.data_dir, args.benchmark, start, end,
                           setup="both", top_pct=0.30, target_r=2.5,
                           output=out / f"{period}_strict")
        rows.append({"period": period, "regime": "strict_close_gt_sma50_gt_sma200", **strict})

    model.make_signals = _original_make_signals
    comparison = pd.DataFrame(rows)
    comparison.to_csv(out / "regime_comparison.csv", index=False)
    (out / "regime_comparison.json").write_text(
        json.dumps(rows, indent=2, default=str), encoding="utf-8"
    )
    print(comparison[[
        "period", "regime", "final_equity", "net_profit", "trades",
        "win_rate_pct", "profit_factor", "max_drawdown_pct"
    ]].to_string(index=False), flush=True)


if __name__ == "__main__":
    main()
