# Portfolio Risk Policy — Nifty 500 Swing Paper Trading

Status: approved research configuration; paper-only. This document does not authorize live trading.
Branch: paper-trading-test
Virtual capital: INR 100,000

## Trade exit rules
- Fixed take-profit target: +10% from the actual paper entry price.
- Fixed protective stop-loss: -5% from the actual paper entry price.
- Nominal reward-to-risk ratio: 2:1 before costs, gaps and slippage.
- Apply the target and stop to each position; whichever is reached first closes the paper position. If a gap crosses the stop, record the realistic gap fill and loss overshoot rather than assuming a fill at the stop price.
- Backtest these fixed exits against the existing technical-exit baseline; do not assume they improve performance until results confirm it.

## Performance target
- Target out-of-sample win rate: at least 50%, measured after estimated transaction costs.
- Win rate is a research target, not a guaranteed result or a setting that can be forced. Report it alongside profit factor, expectancy, average win/loss, trade count, annual results and maximum drawdown.
- Do not accept a strategy solely because it reaches 50% wins; it must remain profitable after costs and pass the existing drawdown and data-quality checks.

## Risk limits
- Planned risk per trade: 0.75% of initial capital (INR 750).
- With a 5% stop, position sizing is capped by risk budget: INR 750 / 5% = INR 15,000 notional per position (before costs), even though the absolute allocation ceiling remains 20% (INR 20,000).
- Maximum simultaneous positions: 5.
- Maximum aggregate planned open risk: 3.75% of initial capital (INR 3,750).
- Maximum allocation per position: 20% of initial capital, subject to the lower risk-based position size.
- Daily loss circuit-breaker: 1.5% of initial capital; no new entries for the remainder of that session.
- Drawdown warning: 3.0% from the highest recorded portfolio equity.
- Risk reduction: at 4.0% drawdown, halve new-trade risk to 0.375% (INR 375); with a 5% stop, this implies INR 7,500 notional per position.
- Hard drawdown stop: at 5.0% drawdown, cancel pending entries and stop opening new positions. Continue managing existing positions and protective exits.
- Re-enable new entries only after drawdown recovers to 3.0% or less; retain half-size risk for the first five new paper trades, then restore normal sizing only if the drawdown remains below 3.0%.

## Drawdown definition
Drawdown = (highest recorded marked-to-market portfolio equity - current marked-to-market portfolio equity) / highest recorded marked-to-market portfolio equity.
Include realised and unrealised P&L and estimated transaction costs. Persist the equity high-water mark across paper-engine runs.

## Validation requirements
- Run the drawdown-control backtest on adjusted historical prices.
- Report development and validation periods separately, including win rate, max drawdown, profit factor, expectancy, trade count, annual results and costs.
- Stress test with higher transaction costs and delayed entries.
- If the 5% hard-stop rule is breached due to gaps/slippage, report the overshoot; never describe 5% as a guaranteed loss ceiling.
- Keep the system paper-only until all pre-agreed out-of-sample performance and data-quality gates pass.

## Important
A stop order or circuit-breaker cannot guarantee a maximum loss during overnight gaps, illiquidity, bad data or exceptional market conditions. This policy is a research risk budget, not a promise of capital protection.
