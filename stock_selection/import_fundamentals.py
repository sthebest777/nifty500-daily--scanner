"""Import downloaded free-source fundamentals CSVs into the engine's canonical file."""
import argparse
import csv
import re
from datetime import date
from pathlib import Path

OUTPUT = Path("data/fundamentals.csv")
FIELDS = [
    "symbol", "company_name", "sector", "quarter",
    "sales_growth_yoy_pct", "profit_growth_yoy_pct", "roe_pct",
    "roce_pct", "debt_equity", "operating_cash_flow_positive",
    "data_source", "updated_date",
]
ALIASES = {
    "symbol": ["symbol", "nse_symbol", "nse code", "nse_code", "trading_symbol"],
    "company_name": ["company_name", "company", "name"],
    "sector": ["sector", "industry"],
    "quarter": ["quarter", "period", "period_ending", "reporting_period"],
    "sales_growth_yoy_pct": ["sales_growth_yoy_pct", "revenue_growth_quarter_yoy_pct",
        "sales_growth", "qtr_sales_var", "quarterly_sales_growth",
        "Revenue Growth Quarter YoY (%)", "Revenue growth (quarter, YoY) (%)"],
    "profit_growth_yoy_pct": ["profit_growth_yoy_pct", "net_profit_growth_quarter_yoy_pct",
        "profit_growth", "qtr_profit_var", "quarterly_profit_growth",
        "Net Profit Growth Quarter YoY (%)", "Net profit growth (quarter, YoY) (%)"],
    "roe_pct": ["roe_pct", "roe", "return_on_equity"],
    "roce_pct": ["roce_pct", "roce", "return_on_capital_employed"],
    "debt_equity": ["debt_equity", "debt_to_equity", "debt/equity"],
    "operating_cash_flow_positive": ["operating_cash_flow_positive", "ocf_positive",
        "positive_operating_cash_flow"],
    "operating_cash_flow": ["operating_cash_flow", "cash_from_operating_activities",
        "net_cash_from_operating_activities", "cash_flow_from_operating_activities",
        "operating cash flow", "cash flow from operating activities"],
    "data_source": ["data_source", "source", "source_name"],
    "updated_date": ["updated_date", "as_of_date", "download_date"],
}


def norm_key(key):
    return re.sub(r"[^a-z0-9]", "", str(key).strip().lower())


def first(row, aliases):
    lookup = {norm_key(k): v for k, v in row.items()}
    for alias in aliases:
        value = lookup.get(norm_key(alias), "")
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def normalise(row, source_label):
    result = {field: first(row, aliases) for field, aliases in ALIASES.items()
              if field in FIELDS}
    if not result["symbol"]:
        raise ValueError("A source row has no NSE symbol.")
    result["symbol"] = result["symbol"].upper().strip()
    for field in ("sales_growth_yoy_pct", "profit_growth_yoy_pct", "roe_pct",
                  "roce_pct", "debt_equity"):
        value = result[field].replace(",", "").replace("%", "").strip()
        if value:
            float(value)
            result[field] = value
    if not result["operating_cash_flow_positive"] and result.get("operating_cash_flow"):
        amount = result["operating_cash_flow"].replace(",", "").strip()
        result["operating_cash_flow_positive"] = "yes" if float(amount) > 0 else "no"
    ocf = result["operating_cash_flow_positive"].lower()
    if ocf in {"true", "1", "positive", "yes", "y"}:
        result["operating_cash_flow_positive"] = "yes"
    elif ocf in {"false", "0", "negative", "no", "n"}:
        result["operating_cash_flow_positive"] = "no"
    elif ocf:
        raise ValueError(f"Unrecognised operating cash flow flag for {result['symbol']}: {ocf}")
    result["data_source"] = result["data_source"] or source_label
    result["updated_date"] = result["updated_date"] or date.today().isoformat()
    return result


def read_rows(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"{path} has no header row.")
        return list(reader)


def import_file(input_path, source_label, cashflow_path=None):
    rows = [normalise(row, source_label) for row in read_rows(input_path)]
    if not rows:
        raise ValueError("Input CSV contains no data rows.")
    symbols = [row["symbol"] for row in rows]
    if len(symbols) != len(set(symbols)):
        raise ValueError("Duplicate NSE symbols found; resolve duplicates before import.")
    if cashflow_path:
        cashflow_by_symbol = {}
        for source_row in read_rows(cashflow_path):
            symbol = first(source_row, ALIASES["symbol"]).upper()
            if not symbol:
                raise ValueError("A cash-flow row has no NSE symbol.")
            cashflow_by_symbol[symbol] = source_row
        for row in rows:
            cashflow = cashflow_by_symbol.get(row["symbol"])
            if cashflow:
                flag = first(cashflow, ALIASES["operating_cash_flow_positive"]).lower()
                amount = first(cashflow, ALIASES["operating_cash_flow"]).replace(",", "").strip()
                if flag in {"true", "1", "positive", "yes", "y"}:
                    row["operating_cash_flow_positive"] = "yes"
                elif flag in {"false", "0", "negative", "no", "n"}:
                    row["operating_cash_flow_positive"] = "no"
                elif flag:
                    raise ValueError(f"Unrecognised operating cash flow flag for {row['symbol']}: {flag}")
                elif amount:
                    row["operating_cash_flow_positive"] = "yes" if float(amount) > 0 else "no"
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    required = ("sales_growth_yoy_pct", "profit_growth_yoy_pct", "roe_pct",
                "roce_pct", "debt_equity", "operating_cash_flow_positive")
    complete = sum(all(row[field].strip() for field in required) for row in rows)
    print(f"Imported {len(rows)} rows into {OUTPUT}; complete fundamentals: {complete}; incomplete: {len(rows)-complete}.")
    print("No missing metric was estimated or fabricated.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Import downloaded fundamentals CSV.")
    parser.add_argument("--input", required=True, help="Company-metrics CSV export")
    parser.add_argument("--cashflow", help="Optional annual operating cash-flow CSV export")
    parser.add_argument("--source", default="Free-source CSV export", help="Source label")
    args = parser.parse_args()
    import_file(args.input, args.source, args.cashflow)
