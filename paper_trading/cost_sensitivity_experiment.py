"""Transaction-cost stress test for a fixed, preselected smart-momentum setup.

Keeps signals, dates, sizing and exits unchanged; varies estimated one-way costs.
This is a robustness check, not a strategy optimization or live-trading approval.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import pandas as pd
from . import smart_momentum_backtest as model

COST_SCENARIOS = (0.0010, 0.0015, 0.0025, 0.0035)
PERIODS = (
    ("development", "2019-10-01", "2023-12-31"),
    ("validation", "2024-01-01", "2025-12-31"),
)


def run_stress(data_dir: str, benchmark_path: str, output: str) -> pd.DataFrame:
    out = Path(output)
    out.mkdir(parents=True, exist_ok=True)

    # Prepare the complete historical panel once. Every scenario reuses identical data.
    frames, benchmark, panel = model.prepare(data_dir, benchmark_path)
    original_prepare = model.prepare
    original_cost = model.COST_PER_SIDE
    model.prepare = lambda *_args, **_kwargs: (frames, benchmark, panel)

    rows = []
    try:
        for period, start, end in PERIODS:
            for cost in COST_SCENARIOS:
                model.COST_PER_SIDE = cost
                result = model.run(
                    data_dir, benchmark_path, start, end,
                    setup="both", top_pct=0.30, target_r=2.5,
                )
                rows.append({
                    "period": period,
                    "cost_per_side_pct": round(cost * 100, 3),
                    **result,
                })
                print(
                    f"{period} | cost/side={cost:.2%} | "
                    f"return={result['net_profit']:+,.2f} | "
                    f"PF={result['profit_factor']} | "
                    f"DD={result['max_drawdown_pct']:.2f}% | "
                    f"trades={result['trades']}",
                    flush=True,
                )
    finally:
        model.prepare = original_prepare
        model.COST_PER_SIDE = original_cost

    frame = pd.DataFrame(rows)
    frame.to_csv(out / "cost_sensitivity.csv", index=False)
    (out / "cost_sensitivity.md").write_text(
        "# Transaction-cost sensitivity\n\n"
        "Fixed setup: combined breakout/pullback, top 30% momentum, 2.5R target. "
        "Only the estimated one-way transaction cost changes.\n\n"
        + "\\n```text\\n"
        + frame[[
            "period", "cost_per_side_pct", "final_equity", "net_profit",
            "trades", "win_rate_pct", "profit_factor", "max_drawdown_pct",
        ]].to_string(index=False)
        + "\\n```\\n"
        + "\n\nCosts are illustrative all-in proxies, not broker-specific charges. "
        "Historical constituent and corporate-action biases remain.\n",
        encoding="utf-8",
    )
    return frame


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default="nse-data")
    parser.add_argument("--benchmark", default="nse-data/benchmark/NIFTY500.csv")
    parser.add_argument("--output", default="cost_sensitivity_results")
    args = parser.parse_args()
    run_stress(args.data_dir, args.benchmark, args.output)


if __name__ == "__main__":
    main()
