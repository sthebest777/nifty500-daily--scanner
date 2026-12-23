# Quarterly fundamentals — collection, import and quality control

The engine consumes `data/fundamentals.csv`. The test branch now contains a small **verified partial-data seed** from the publicly visible Screener Nifty 500 screen. It includes only quarterly sales growth, quarterly profit growth and ROCE where displayed. Missing ROE, debt/equity and operating-cash-flow values are intentionally blank, so these rows are **not eligible** until completed.

## Free data collection route

1. Open [MCAPITAL Financial Market Data Downloader](https://mcapital.in/tools/financial-market-data-downloader).
2. Create/sign in to its free account. Select the Nifty 500 companies (or download all companies and filter to Nifty 500).
3. Export the company-metrics CSV with NSE symbol, company, sector, quarterly revenue/sales growth, quarterly net-profit growth, ROE, ROCE and debt/equity.
4. If the metrics export does not contain operating cash flow, download the annual financial/cash-flow export separately as `data/source_exports/annual_cashflow.csv` and pass it with `--cashflow`. Verify the latest annual operating cash flow against company filings. Do not infer cash flow from profit.
5. Save the combined file as `data/source_exports/fundamentals_export.csv` in this branch. Keep the original download as an audit copy.
6. Run:
   ```bash
   python -m stock_selection.import_fundamentals --input data/source_exports/fundamentals_export.csv --cashflow data/source_exports/annual_cashflow.csv --source "MCAPITAL export + company filings"
   ```
7. Review the printed complete/incomplete row counts, commit the updated `data/fundamentals.csv`, then run the paper-only engine workflow.

The importer accepts canonical field names and common aliases. It rejects duplicate symbols, non-numeric financial values and unrecognised cash-flow flags. It never fills missing data. The importer writes the normalized file, so retain a copy of the seeded CSV before replacing it if you want an audit trail.

## Current seeded data and limitations

The seed uses values visible in the [Screener Nifty 500 screen](https://www.screener.in/company/CNX500/) as checked on 2026-12-23. It is a partial sample, not a complete Nifty 500 fundamentals dataset. Screener's displayed screen includes latest quarterly sales/profit variation and ROCE for some listed constituents; it does not provide every field needed by this scoring model in that table. Do not label these rows as fully verified or eligible.

For a complete row, verify:
- latest reported quarter's YoY revenue growth and net-profit growth (prefer consolidated numbers consistently);
- latest annual ROE, ROCE and debt/equity;
- positive/negative operating cash flow from the latest annual cash-flow statement.

Use company investor-relations filings and [NSE Integrated Filing – Financials](https://www.nseindia.com/companies-listing/corporate-filings-financial-results) to verify source figures. Record reporting period, source and update date. Where a field is unavailable, leave it blank.

## CSV schema

`symbol,company_name,sector,quarter,sales_growth_yoy_pct,profit_growth_yoy_pct,roe_pct,roce_pct,debt_equity,operating_cash_flow_positive,data_source,updated_date`

Percentages are numeric values without a percent sign. Debt/equity is a ratio. Operating cash flow must be `yes` or `no`.

## Eligibility and safety

A row missing any required fundamental field is marked incomplete by the stock ranking engine and excluded from eligible paper-trade candidates. This is deliberate. The daily workflow remains manual-only; no broker connection or live orders are enabled.
