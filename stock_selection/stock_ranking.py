from stock_selection.fundamental_analysis import calculate_fundamental_score
from stock_selection.technical_analysis import calculate_technical_score
from stock_selection.risk_scoring import calculate_risk_score


REQUIRED_FIELDS = (
    "sales_growth_yoy_pct",
    "profit_growth_yoy_pct",
    "roe_pct",
    "roce_pct",
    "debt_equity",
    "operating_cash_flow_positive",
    "close",
    "sma10",
    "sma21",
    "relative_strength_pct",
    "breakout_20d",
    "volume_ratio",
    "rsi",
    "atr_pct",
    "avg_daily_turnover",
    "abnormal_gap",
)


def has_complete_inputs(row):
    """Require all scoring inputs before assigning a stock-selection category."""
    for field in REQUIRED_FIELDS:
        value = row.get(field)
        if value is None or str(value).strip() == "":
            return False
    return True


def rank_stock(row):
    """Score one merged stock record and return a transparent result."""
    fundamental = calculate_fundamental_score(row)
    technical = calculate_technical_score(row)
    risk = calculate_risk_score(row)
    total = fundamental + technical + risk

    complete = has_complete_inputs(row)
    if not complete:
        category = "INCOMPLETE DATA"
    elif total >= 85:
        category = "EXCELLENT"
    elif total >= 75:
        category = "STRONG"
    elif total >= 65:
        category = "WATCHLIST"
    else:
        category = "REJECT"

    return {
        "symbol": row.get("symbol", "UNKNOWN"),
        "fundamental_score": fundamental,
        "technical_score": technical,
        "risk_score": risk,
        "total_score": total,
        "data_complete": complete,
        "category": category,
    }


def rank_stocks(rows):
    """Rank complete records first; incomplete records remain visible at the bottom."""
    results = [rank_stock(row) for row in rows]
    return sorted(
        results,
        key=lambda item: (item["data_complete"], item["total_score"]),
        reverse=True,
    )


if __name__ == "__main__":
    print("Stock ranking module ready. Import rank_stock() or rank_stocks().")
