# Quarterly fundamentals CSV — maintenance guide

The Smart Stock Selection workflow reads `data/fundamentals.csv`. Keep one current row per NSE symbol. The file is deliberately a manually maintained input: the engine does not invent financial values or scrape unverified figures.

## Free sources to use

Use these sources in this order:

1. **Company investor-relations website** — quarterly results, investor presentations, annual reports and cash-flow statements.
2. **NSE corporate filings** — exchange-filed quarterly results and annual reports: https://www.nseindia.com/companies-listing/corporate-filings-financial-results
3. **Screener.in** — free company financial summaries and ratios; cross-check important figures against the company's filings: https://www.screener.in/

## CSV field instructions

- `symbol`: exact NSE trading symbol, e.g. `RELIANCE`.
- `company_name`, `sector`: descriptive fields.
- `quarter`: reporting period, e.g. `Q2 FY27`.
- `sales_growth_yoy_pct`: year-on-year sales/revenue growth percentage for the latest reported quarter.
- `profit_growth_yoy_pct`: year-on-year net-profit growth percentage for the same quarter.
- `roe_pct`, `roce_pct`: latest reported annual ROE and ROCE percentages.
- `debt_equity`: debt-to-equity ratio (not a percentage).
- `operating_cash_flow_positive`: enter only `yes` or `no`, based on the latest annual cash-flow statement.
- `data_source`: source name and/or URL used.
- `updated_date`: date checked, in YYYY-MM-DD format.

Enter numeric percentages as numbers only (e.g. `12.5`, not `12.5%`). Do not enter commas in numbers. Do not use estimates, stale values, or blank placeholders to make a company appear complete.

## Important safeguards

- One row per symbol; remove/replace the older row when a new quarterly result is checked.
- If a value is unavailable or unclear, leave it blank. That stock will be marked **INCOMPLETE DATA** and excluded from eligible paper-trade candidates.
- Do not copy figures from one company to another.
- The current CSV is a blank template. Until genuine data is added, the daily report is expected to show zero eligible candidates.
- This is a research and paper-only screening aid, not a recommendation to buy or sell.
