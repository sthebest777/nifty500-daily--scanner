import csv
from pathlib import Path

CSV_FILE = Path("data/fundamentals.csv")


def calculate_fundamental_score(row):
    score = 0

    def number(field):
        try:
            return float(row.get(field, 0) or 0)
        except (ValueError, TypeError):
            return 0

    # Sales growth: 8 marks
    if number("sales_growth_yoy_pct") >= 10:
        score += 8
    elif number("sales_growth_yoy_pct") >= 5:
        score += 4

    # Profit growth: 10 marks
    if number("profit_growth_yoy_pct") >= 15:
        score += 10
    elif number("profit_growth_yoy_pct") >= 5:
        score += 5

    # ROE: 7 marks
    if number("roe_pct") >= 15:
        score += 7
    elif number("roe_pct") >= 10:
        score += 3

    # ROCE: 5 marks
    if number("roce_pct") >= 15:
        score += 5
    elif number("roce_pct") >= 10:
        score += 2

    # Debt/equity: 3 marks
    if number("debt_equity") <= 0.5:
        score += 3
    elif number("debt_equity") <= 1:
        score += 1

    # Positive operating cash flow: 2 marks
    if row.get("operating_cash_flow_positive", "").strip().lower() == "yes":
        score += 2

    return score


def main():
    if not CSV_FILE.exists():
        print("Fundamentals CSV not found.")
        return

    with CSV_FILE.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    print("Fundamental Analysis")
    print("--------------------")

    for row in rows:
        score = calculate_fundamental_score(row)
        print(f'{row.get("symbol", "UNKNOWN")}: {score}/35')


if __name__ == "__main__":
    main()
