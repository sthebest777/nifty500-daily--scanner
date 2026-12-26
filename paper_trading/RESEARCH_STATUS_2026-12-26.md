# Nifty 500 Swing Research Status — 2026-12-26

Scope: Nifty 500 cash-equity swing only. Paper trading and historical research only. No derivatives, broker integration, or live orders.

## Verified GitHub runs
- Swing breakout unit tests: passed (run 51940467362).
- Strategy parameter experiments: passed (run 51901938191).
- Smart-momentum research, including regime and transaction-cost experiments: passed (run 51885901411).
- Historical swing backtest: passed (run 51557869814).

A successful workflow means the code completed; it does not mean the strategy is profitable or approved.

## Results that matter
- Breakout baseline, 2024–2025 validation: net +₹13,941 on ₹1 lakh; 169 trades; profit factor 1.174; max drawdown 13.90%.
- Smart-momentum best tested validation row (combined breakout + pullback, top 30% momentum rank, 2.5R target): net +₹23,304; 227 trades; profit factor 1.194; max drawdown 24.16%.
- At 0.25% estimated cost per side, that smart-momentum validation row falls to +₹15,008, PF 1.120 and 27.17% max drawdown.
- Strict market-regime filter did not improve validation: the tested 2024–2025 row lost ₹32,378 with PF 0.705 and 41.79% drawdown.

## Decision
NO-GO for live capital. The best validation profit factor remains below 1.30 and drawdown exceeds the moderate-risk ceiling of 10%. The tested strategy is not yet robust enough to promote.

## Data limitations
The historical dataset uses current constituents across the full history and raw/unadjusted Bhavcopy prices. Survivorship and corporate-action biases remain. Estimated costs are proxies, not a broker-specific tariff. A point-in-time constituent universe and adjusted price history are required before treating the backtest as decision-grade.

## Next research actions
1. Repair/replace the historical dataset with corporate-action-adjusted prices and point-in-time constituents, or clearly restrict conclusions to exploratory research.
2. Keep breakout, pullback and combined variants separate; test walk-forward periods and untouched holdout data.
3. Add realistic gap, liquidity, slippage and charges stress tests.
4. Keep ₹1,00,000 virtual capital, max five positions and 2–20 session holding period; retain the moderate-risk sizing budget and do not increase risk to chase returns.
5. Continue paper-only until all predeclared validation gates are met: at least 100 out-of-sample trades, PF >= 1.30, max drawdown <= 10%, positive net expectancy after costs, and robustness across years/sectors and stress tests.
