# Swing Research Decision — 28 Dec 2026

Branch: `paper-trading-test`  
Capital: ₹1,00,000 virtual  
Scope: Nifty 500 cash equities only; 2–20 sessions; paper/research only.

## Verified latest run

Historical Swing Backtest run 6 completed successfully on 27 Dec 2026. It downloaded the split/bonus-adjusted OHLCV artifact, verified at least 400 symbol files, ran the portfolio breakout and independent momentum backtests, generated monthly target reports, and uploaded the results artifact.

Artifact: `adjusted-nifty500-swing-backtest-results`  
Workflow: https://github.com/sthebest777/nifty500-daily--scanner/actions/runs/52136853620

## Out-of-sample validation (2024–2025)

All tested variants used a fixed 5% stop and 10% target, ₹1 lakh starting capital and estimated costs of 0.15% per side.

| Variant | Trades | Win rate | Net P&L | Profit factor | Max drawdown |
|---|---:|---:|---:|---:|---:|
| Breakout, top 30% | 194 | 43.30% | +₹8,249.88 | 1.099 | 17.30% |
| Breakout, top 40% | 211 | 42.65% | +₹9,897.63 | 1.110 | 21.20% |
| Pullback, top 30% | 240 | 33.75% | -₹26,534.27 | 0.775 | 35.45% |
| Combined, top 30% | 251 | 37.05% | -₹5,067.25 | 0.957 | 27.01% |
| Combined, top 40% | 242 | 40.50% | +₹9,868.00 | 1.092 | 20.33% |

Note: the breakout portfolio-level summary in the same artifact reports +₹23,456.28 across 500 trades, 42.20% win rate, PF 1.114 and 22.50% max drawdown. It is a separate run configuration and should not be conflated with the parameter-grid rows above.

## ₹10,000 monthly target

The generated monthly report shows **zero ₹10,000 target-hit months in all 24 validation months** for the tested validation variants. Best average monthly P&L among the validation grid was approximately ₹412 (combined top 40%); this is far below the ₹10,000/month objective.

## Decision

**NO-GO for live capital.** No tested validation variant meets the moderate-risk limits (PF ≥ 1.30 and max drawdown ≤ 10%), and none achieved ₹10,000 in any validation month. The 50% win-rate research target was not achieved; the best reported validation win rate in the parameter grid was 43.30%.

## Data caveats

The adjusted dataset applies verified split/bonus factors to 133 events and reduced the audit flags from 200 to 77. It does not resolve all remaining event flags, demergers and other non-split corporate actions, or current-constituent survivorship bias. The momentum result JSON still carries a generic warning that says unadjusted Bhavcopy prices; this metadata should be corrected or explicitly reconciled before publishing those figures as adjusted-data results.

## Next experiment — pre-registered

1. Do not tune on 2024–2025 validation results.
2. Use 2019–2023 development data only to compare a small, predeclared set of entry filters and risk controls; keep breakout and pullback separate.
3. Add gap-through stop, slippage and higher-cost stress tests; report actual filled exit prices and net expectancy.
4. Freeze the selected rules before one final validation rerun. Keep a separate untouched future paper period.
5. Retain ₹1 lakh virtual capital, maximum five positions and 0.75% planned risk per trade. No increase in risk to chase the monthly target.

A green workflow means the code ran; it does not establish profitability. No live orders or broker integration are authorized by this research.
