# Smart Momentum Selector — Research Specification

Status: experimental design only. Not approved for live trading.
Branch: paper-trading-test. Existing scanner.py and main branch must remain untouched.

## Objective
Select a small number of liquid Nifty 500 stocks for manual 2–20 session swing trades. Initial paper capital ₹100,000; risk budget ₹1,000 per trade; maximum five simultaneous positions; maximum ₹20,000 initial allocation per position. No broker integration or automatic orders.

## Research ideas reviewed
- Cross-sectional, volatility-adjusted 6-month momentum with the most recent week skipped.
- Relative-strength percentile and sector leadership rather than merely requiring stock return to exceed the index.
- Separate breakout and pullback-reclaim entry families.
- ATR-based risk sizing/stops and market-regime gating.
These ideas were found in public repositories including kumrohit/momentum_swing_india, KTS-o7/open-breakout-scanner, code4kunal/momentum-algo, PKScreener and charan-r5/nse-trading-toolkit. Repository claims are hypotheses, not independently verified performance evidence.

## Proposed model (to implement as a separate strategy)
### Universe and data
- Nifty 500 constituents available for each historical date wherever point-in-time membership can be obtained.
- Daily OHLCV; exclude illiquid names using 20-session average traded value >= ₹5 crore.
- Do not use current MCAPITAL fundamentals retrospectively. For any live paper signal, fundamental snapshot must have an as-of/report date no later than signal date.
- Adjust for splits/bonus or explicitly exclude affected windows; report survivorship and corporate-action limitations.

### Market regime
- Full risk: Nifty 500 close above 50 DMA and 200 DMA, with 50 DMA above 200 DMA.
- Cautious: close above 200 DMA but below 50 DMA; halve new risk or require stronger score.
- Cash/no new longs: close below 200 DMA.

### Cross-sectional stock ranking
- Compute 63-session and 126-session returns, both ending five sessions before signal date (skip-week momentum).
- Divide each return by 20-session realised volatility to penalise unstable price paths.
- Rank the combined momentum score across the eligible universe; retain top 30% (test top 20%, 30%, 40% as predeclared variants).
- Add 63-session relative strength versus Nifty 500 and sector-relative strength where sector history is available.
- Do not use future constituents or future data in historical ranks.

### Entry family A — breakout
- Close above prior 20-session high (prior bars only).
- Relative volume >= 1.8x prior 20-session average.
- Close above 20 EMA, 50 DMA and 200 DMA; 50 DMA > 200 DMA.
- RSI is a soft ranking feature, not a hard 55–70 gate; avoid rejecting strong trends solely because RSI > 70.
- Require top-30% momentum rank and positive 63-session relative strength.

### Entry family B — pullback reclaim
- Stock remains in primary uptrend: close above 50 DMA and 200 DMA; 50 DMA > 200 DMA.
- During the prior 1–5 sessions price touched/undercut 20 EMA without violating the 50 DMA trend filter.
- Signal-day close reclaims 20 EMA and closes in the upper 40% of its daily range.
- Volume >= 1.2x prior 20-session average; require top-30% momentum rank.
- This setup is tested independently from breakout; do not mix results until each has its own validation evidence.

### Entry, risk and exit
- Signal at completed close; enter next session open only.
- Skip if opening gap > 2.5% above signal close.
- Initial stop: max(21 EMA, entry - 2.0 * ATR14) is NOT assumed safe; test stop alternatives separately. Use the tighter valid technical stop only if distance is between 2% and 7%; otherwise skip.
- Quantity = min(₹1,000 / per-share stop risk, ₹20,000 / entry price, available cash / entry price).
- Maximum five positions. Limit sector concentration to two open positions per sector when reliable sector labels exist.
- Test exits separately: 2R fixed target; 2.5R fixed target; trailing 2*ATR; time exit after 20 sessions. Stop takes precedence if stop and target both hit on same daily bar.
- Include realistic brokerage, STT, exchange charges, GST, stamp duty, slippage and gap risk; replace the earlier flat 0.10%/side assumption with a documented cost model before final approval.

## Validation protocol
1. Unit-test all indicators, no-lookahead dates, ranking, position sizing, gap handling, stop/target collision, corporate actions and missing bars.
2. Use chronological development/validation/test periods; no parameter selection on final holdout.
3. Compare against existing breakout baseline and Nifty 500 buy-and-hold.
4. Report trade count, PF, expectancy, CAGR, max drawdown, exposure, turnover, average holding time, costs, yearly and sector breakdown.
5. Stress test 1–2 bar entry delay, higher costs, slippage and alternate universe definitions.
6. Require >=100 trades, positive validation and holdout expectancy, PF >=1.30, max drawdown <=10%, and no single year/sector contributing most profits. These are go/no-go research thresholds, not guarantees.

## Current baseline evidence (existing experiment, not this proposed strategy)
- Validation 2024–2025 baseline: PF 1.174, max drawdown 13.90%.
- 1.8x volume variant: PF 1.206, max drawdown 13.19%.
- 2.5R target variant: PF 1.226, max drawdown 14.49%.
None meets the current go/no-go thresholds. The proposed model must be implemented and tested independently; no claim of improved performance is made yet.
