# Corporate Action Reconciliation Results — 26 Dec 2026

## Outcome

The historical audit produced 200 unique flagged symbol/date events. These were matched against an archived NSE corporate-action dataset published by TejHQ on Hugging Face. The dataset card states that its source is NSE/BSE official bhavcopy and corporate-action feeds; this is a third-party processed mirror, not a direct NSE download. The mirror is pinned to dataset revision `f5d0294`.

- Flagged unique symbol/date events: **200**
- Events with at least one exact-date corporate-action match: **129**
- Events with no exact-date action match: **71**
- Matched action records: **135** (some symbol/date pairs have more than one action, e.g. split plus bonus)
- Matched action records by type: **72 bonus, 56 split, 3 demerger, 2 dividend, 2 rights**

## Interpretation

The data confirms that many of the very large price discontinuities are associated with corporate actions, particularly bonuses and face-value splits. It does **not** establish that every flagged row is fully explained by the action, nor that every unmatched row is erroneous. Some unmatched events may be genuine market moves, financing/restructuring events, symbol/ISIN transitions, or events not classified in the mirror.

## Data safety

- No raw OHLCV values were changed.
- No flagged stock was automatically excluded.
- No adjustment factor was automatically applied.
- The reconciliation output retains the source action description and ISIN where available.

## Next validation gate

1. Review split and bonus ratios against the original corporate-action notice and compare the expected theoretical price/volume adjustment with the observed bhavcopy discontinuity.
2. Review demergers separately; price impact depends on the exchange's ex-date price discovery and cannot be treated as a simple split.
3. Leave unmatched events unresolved until supported by a reliable source.
4. Build a separately versioned adjusted OHLCV dataset, then rerun the data-quality audit and swing backtest.
5. Address point-in-time Nifty 500 membership / survivorship bias before treating backtest returns as robust.

## Reproducibility

- Workflow: https://github.com/sthebest777/nifty500-daily--scanner/actions/runs/51983231879
- Artifact: `nse-corporate-action-reconciliation` (contains `corporate_actions.json` and `corporate_action_reconciliation.csv`)
- Source dataset: https://huggingface.co/datasets/tejhq/indian-markets/tree/main/actions
- Dataset documentation: https://huggingface.co/datasets/tejhq/indian-markets/blob/main/README.md
- Branch: `paper-trading-test`

**Decision:** This is a successful reconciliation pass, not approval to use the raw data for live trading. Strategy backtesting remains on hold until adjustments are independently verified and survivorship bias is addressed.
