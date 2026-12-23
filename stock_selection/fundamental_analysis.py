import csv
from pathlib import Path

CSV_FILE = Path("data/fundamentals.csv")


def calculate_fundamental_score(row):
    """Return a provisional fundamental score out of 35."""
    score = 0

    def number(field):
        value = row.get(field)
        if value is None or str(value).strip() == "":
            return None
        try:
            return float(value)
        except (ValueError, TypeError):
            return None

    sales = number("sales_growth_yoy_pct")
    if sales is not None:
        if sales >= 10:
            score += 8
        elif sales >= 5:
            score += 4

    profit = number("profit_growth_yoy_pct")
    if profit is not None:
        if profit >= 15:
            score += 10
        elif profit >= 5:
            score += 5

    roe = number("roe_pct")
    if roe is not None:
        if roe >= 15:
            score += 7
        elif roe >= 10:
            score += 3

    roce = number("roce_pct")
    if roce is not None:
        if roce >= 15:
            score += 5
        elif roce >= 10:
            score += 2

    debt_equity = number("debt_equity")
    if debt_equity is not None:
        if debt_equity <= 0.5:
            score += 3
        elif debt_equity <= 1:
            score += 1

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
