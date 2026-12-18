# Nifty 500 Swing Paper Trading

This is a separate, paper-only module for the existing Nifty 500 scanner. It does not modify `scanner.py`, the existing daily workflow, or send broker orders.

## Initial settings

- Virtual capital: INR 100,000
- Risk budget: 1% of current portfolio equity per new trade
- Maximum open positions: 5
- Holding period: maximum 20 subsequent NSE sessions
- Stop: 2 × ATR(14), calculated using data available on the signal date
- Target: 2R from entry
- Estimated transaction cost: 0.10% per side (rough simulation assumption; verify/adjust before relying on results)

## Execution sequence

1. Existing `scanner.py` generates `daily_signals.csv` after the market closes.
2. A BUY signal is queued, not filled on its signal-day close.
3. On the next available NSE session, a pending signal is simulated at that session's opening price.
4. Open positions are checked against daily open/high/low/close. If stop and target are both touched in one daily candle, stop is assumed first (conservative).
5. Positions are closed at stop, target, or after 20 subsequent trading sessions.
6. The engine writes `paper_portfolio_report.md`, `paper_positions.csv`, `paper_trades.csv`, and `paper_portfolio_summary.json`.

## Running locally

Install the repository requirements, then:

```bash
python scanner.py
python -m unittest discover -s paper_trading -p 'test_*.py'
cd paper_trading
python run_paper.py
```

The GitHub Actions workflow runs unit tests on pull requests. After merge, use the Actions tab to manually run **Nifty 500 Swing Paper Trading**. It runs the scanner first, then the paper engine, and uploads the portfolio report as an artifact.

## State persistence

GitHub Actions runners are temporary. The workflow uses the Actions cache to carry `paper_trading/state.json` between runs. Caches can expire or be evicted; download the portfolio-state artifact regularly and retain a backup. This is suitable for an initial paper-trading trial, not as a permanent financial ledger.

## Safety and limitations

- No broker API, API key, login, or real order function exists in this module.
- This is a daily-bar simulation. It cannot reproduce queue priority, intraday path, liquidity, slippage, circuit limits, or exact fills.
- The 0.10% per-side cost is an estimate, not a quote for a particular broker or current tax schedule.
- The simulator uses the current official Nifty 500 constituents for its price history; this can introduce survivorship bias in historical research.
- If a daily workflow is missed, pending orders may execute on the next run's available session; inspect the report.
- This is experimental software. Paper results do not guarantee live trading results.
