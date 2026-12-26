# Historical NSE OHLCV Data Quality Audit — 2026-12-26

## Execution
- Branch: `paper-trading-test`
- Workflow run: https://github.com/sthebest777/nifty500-daily--scanner/actions/runs/51982122547
- Result: SUCCESS
- Input: previously downloaded NSE historical-data artifact covering 2019–2025
- Output artifact: `nse-historical-data-quality-audit` (contains symbol_audit_summary.csv, flagged_rows.csv, audit_status_counts.csv)

## Results
- Symbol files audited: 486
- Daily OHLCV rows scanned: 659,104
- PASS: 347 symbols
- REVIEW_REQUIRED: 139 symbols
- Flagged event rows in report: 200
- Flag types: 198 extreme close-to-close moves over 25%; 152 extreme opening gaps over 25%. A row can have both flags.
- Available data spans 2019-01-01 through 2025-12-31; coverage varies by symbol.

## Interpretation and decision
The review flags are not proof of bad data. Large discontinuities can be genuine corporate actions (split, bonus, demerger), price events, or source/data errors. Examples in the report include near-10x price discontinuities, which are consistent with unadjusted split/bonus histories. The audit deliberately did not alter or delete any prices.

**Do not use the raw unadjusted histories for final swing-strategy performance claims yet.** First reconcile flagged dates against reliable corporate-action records, adjust OHLC consistently where verified, and separately investigate unexplained gaps. Do not blanket-exclude all 139 symbols; that would introduce selection bias.

## Next gate
1. Enrich each flagged event with verified corporate-action metadata.
2. Apply split/bonus adjustments consistently to open/high/low/close (volume handled with inverse ratio where appropriate).
3. Re-run data-quality checks on adjusted series.
4. Only then rerun the strategy validation and compare results with the prior raw-data baseline.

The current-universe backfill also remains survivorship-biased; this audit does not fix historical index membership.
