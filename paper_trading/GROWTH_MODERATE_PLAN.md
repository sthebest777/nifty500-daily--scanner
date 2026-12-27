# Nifty 500 Swing — Growth / Moderate Risk Plan

Status: research and paper trading only. No live orders or broker integration.
Branch: `paper-trading-test`.
Capital: ₹1,00,000 virtual capital.

## User-selected mandate
- Objective: capital growth.
- Risk preference: moderate.
- Universe: Nifty 500 cash equities only.
- Holding horizon: 2–20 trading sessions.
- Maximum simultaneous positions: 5.
- Maximum initial allocation per stock: 20% of capital (₹20,000).
- Per-trade planned risk: 0.75% of initial capital (₹750); this is a sizing budget, not a guaranteed maximum loss because gaps/slippage can exceed stops.
- Fixed stop-loss: 5% below actual paper entry price; fixed take-profit: 10% above actual paper entry price (2:1 reward-to-risk before costs and slippage).
- Entry: signal on completed daily close, execute in simulation at next session open; skip opening gaps above 3%.
- Exit: fixed -5% stop or +10% target active from first holding session; if both levels are touched, assume stop first; time exit at 20 sessions.

## Research status — honest baseline
The latest completed parameter experiment (2019–2023 development; 2024–2025 validation) showed:
- Existing breakout baseline: validation profit factor 1.174 and maximum drawdown 13.90%; it does not meet the research gate.
- The separate momentum experiment's best validation row in the tested grid was combined breakout + pullback, top 30% momentum rank, 2.5R target: net +₹23,304 on ₹1 lakh, 227 trades, profit factor 1.194 and max drawdown 24.16%. It also fails the risk gate.
- Current historical data uses present-day constituents and unadjusted prices; survivorship and corporate-action biases remain. The cost assumption is a proxy, not an exact broker tariff.
- Positive backtest P&L alone is not sufficient evidence. No strategy is approved for live capital.

## Research work sequence
1. **Data integrity first:** verify symbol histories, split/bonus adjustments, missing sessions, delisted stocks and point-in-time Nifty 500 membership. Quarantine suspicious price jumps; never silently repair them.
2. **Compare entry families independently:** (A) 20-session breakout, (B) pullback reclaim of 20 EMA in a primary uptrend, (C) cross-sectional 63/126-session volatility-adjusted momentum with a one-week skip. Do not combine until each has separate results.
3. **Market regime:** full-risk only when Nifty 500 is above 50 and 200 DMA and 50 DMA is above 200 DMA; cautious mode below 50 DMA; no new longs below 200 DMA.
4. **Selection:** rank eligible stocks by relative strength and volatility-adjusted momentum; require average traded value >= ₹5 crore; use fundamentals only when their report date is known and no later than the signal date.
5. **Execution realism:** next-session open, gap rejection, stop-gap handling, conservative stop-first collision, and costs including brokerage, STT, exchange charges, GST, stamp duty and slippage. Replace proxy costs with a documented broker-specific model before approval.
6. **Validation:** chronological development, validation and untouched final holdout; walk-forward tests; yearly/sector breakdown; stress tests with higher costs and delayed entries. No parameter tuning on final holdout.

## Go / no-go gate before any live-trading discussion
- At least 100 out-of-sample trades.
- Positive net expectancy after all costs in validation and untouched holdout.
- Profit factor >= 1.30 in both periods.
- Maximum drawdown <= 10% under the moderate-risk profile.
- No single year or sector drives most profits.
- Results remain positive under a higher-cost and one-session-delay stress test.
- If any gate fails: remain paper-only and revise or reject the strategy.

## Daily paper report
Must show date, market regime, BUY candidates ranked by score, entry reference, stop, target, quantity, per-trade risk, open positions, pending entries, realised/unrealised P&L, estimated costs, and reasons for every skipped signal. No signal is a valid result when market conditions are poor.

## Risk note
The 0.75% per-trade sizing budget reduces planned exposure versus the previous 1% setting, but cannot prevent losses from overnight gaps, illiquidity, corporate actions or bad data. Paper results are not a promise of future returns.
