# Split/Bonus Adjustment and Re-Audit — 26 Dec 2026

## Completed

A separate adjusted OHLCV dataset was generated from the historical 2019–2025 NSE files and the pinned TejHQ corporate-action mirror revision `f5d0294`. The raw historical artifact was not modified.

- Source universe files processed: **486**
- Daily OHLCV rows processed: **659,104**
- Split/bonus symbol-date events applied: **133**
- Adjustment rule: for each split or bonus ex-date, multiply all earlier OHLC prices by the action factor and divide earlier volume by the same factor. The ex-date and later rows are unchanged by that event.
- Simultaneous split + bonus actions are combined multiplicatively.
- Demergers, rights, mergers, dividends, buybacks and unclassified actions are not mechanically adjusted by this script.

## Event-level cross-check

For each of the 133 split/bonus events, the combined factor was compared with the observed ex-date opening price relative to the prior close.

- **131 / 133** events had a residual opening gap within ±10% after the factor.
- The largest residuals were approximately +10.9% (ASTRAL, 2019-09-16) and +10.5% (360ONE, 2023-03-02).
- These are diagnostic comparisons, not proof that every historical price is correct. Normal market movement can occur on an ex-date.

## Re-audit of adjusted OHLCV

The existing OHLCV data-quality audit was rerun on the adjusted output:

| Status | Symbols |
|---|---:|
| PASS | 442 |
| REVIEW_REQUIRED | 44 |
| Total | 486 |

The adjusted audit contains **77 flagged rows** across the 44 review-required symbols. The original raw audit had 200 flagged rows. The remaining flags must be reviewed as potential genuine market moves, event-specific adjustments (especially demergers), or data issues; they are not automatically deleted.

## Reproducibility

- Workflow: https://github.com/sthebest777/nifty500-daily--scanner/actions/runs/51983742109
- Artifact: `nse-split-bonus-adjusted-ohlcv`
- Contains: `adjusted_ohlcv/*.csv`, `adjustment_event_diagnostics.csv`, and `adjusted_data_quality_audit/`
- Source actions documentation: https://huggingface.co/datasets/tejhq/indian-markets/blob/main/README.md
- Branch: `paper-trading-test`

## Important limitations / next gate

1. The corporate-action mirror is a third-party processed dataset whose documentation says it is sourced from exchange feeds; individual notices should still be checked for high-impact events.
2. Demerger price discovery is not a simple split/bonus ratio and remains unadjusted.
3. Historical Nifty 500 membership is not yet point-in-time. The existing current-constituent backfill still has survivorship bias.
4. Do not approve strategy performance or live capital on this dataset until point-in-time universe membership and remaining event adjustments are handled, then the backtest is rerun.

**Decision:** Split/bonus adjusted dataset and second-pass audit completed. This is a data-quality improvement, not a live-trading go-ahead.
