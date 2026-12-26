# Nifty 50 Options Swing Research (paper-only)

This isolated branch does not change the cash-market scanner.

## Scope
- Underlying: NIFTY 50 index options only.
- Holding period: 2–10 trading sessions.
- Long options only (CE/PE); no naked selling and no broker integration.
- Paper capital: ₹100,000; risk budget ₹1,000/trade; premium allocation cap ₹20,000/trade; max 2 concurrent positions.
- Signals use end-of-day NIFTY spot/index data. Entry is at the next trading session's option open.
- Contract selection: nearest listed expiry with 14–35 calendar days remaining, ATM strike, matching CE/PE. Exact contract is held; no synthetic rolling.

## Initial hypothesis (research candidate, not a recommendation)
- Bullish: NIFTY close above 20-session high AND 20 EMA > 50 EMA -> buy ATM CE.
- Bearish: NIFTY close below 20-session low AND 20 EMA < 50 EMA -> buy ATM PE.
- One signal per direction per day; no overlapping positions in same underlying.
- Stop: 30% below entry premium; target: 60% above entry premium (2R); time exit after 10 sessions; minimum planned holding 2 sessions except stop/target risk exits.
- Gap/contract liquidity filters: skip if no valid next-session OHLC, zero volume, or premium outside ₹30–₹500. These are tunable assumptions.

## Data contract
Place normalized files under `data/derivatives/`:
- `nifty50_daily.csv`: `date,close` (one row per NIFTY 50 session).
- `nifty50_options_daily.csv`: `date,expiry,strike,option_type,open,high,low,close,volume,open_interest,lot_size`.
Dates parse as YYYY-MM-DD; option_type is CE or PE. Each row represents one listed contract on one trading day. Do not combine contracts or forward-fill missing option bars.
- Historical contract data must retain expired contracts and historical lot sizes. Current-only contracts create survivorship/selection bias.

## Backtest safeguards
- Signal after the close; fill no earlier than next session open.
- Exit prices use daily OHLC and conservative stop-first handling if stop and target both touched.
- Never use a future bar to select an option contract or fill an entry.
- Positions are marked/closed only on the exact contract's available bars.
- Costs are charged on entry and exit. The initial 0.10% per-side estimate is only a placeholder; replace with dated statutory charges and realistic slippage before trusting results.
- Report trade count, win rate, net P&L, profit factor, max drawdown, CAGR, exposure and skipped signals.
- Require out-of-sample and walk-forward validation. No live trading until data quality and robustness are independently reviewed.

## Run locally
```bash
python -m unittest discover -s derivatives/tests -v
python derivatives/run_backtest.py --spot data/derivatives/nifty50_daily.csv --options data/derivatives/nifty50_options_daily.csv --output derivatives/results
```

The repository does not yet contain verified historical NIFTY option contract data. The engine and tests are built first; performance must not be claimed until genuine expired-contract OHLC data is loaded and validated.
