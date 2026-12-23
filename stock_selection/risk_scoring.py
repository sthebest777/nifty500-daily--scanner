def calculate_risk_score(row):
    """Return a provisional risk/quality score out of 15.

    Expected fields:
      atr_pct: ATR as a percentage of closing price
      avg_daily_turnover: average daily traded value in rupees
      abnormal_gap: yes/no flag for a recent abnormal price gap

    Missing or invalid measurements receive no points.
    """
    score = 0

    def number(field):
        value = row.get(field)
        if value is None or str(value).strip() == "":
            return None
        try:
            return float(value)
        except (ValueError, TypeError):
            return None

    # ATR volatility: lower/moderate ATR% earns more quality points.
    atr_pct = number("atr_pct")
    if atr_pct is not None:
        if 1 <= atr_pct <= 4:
            score += 5
        elif 0.5 <= atr_pct < 1 or 4 < atr_pct <= 5:
            score += 3

    # Average daily traded value (INR).
    turnover = number("avg_daily_turnover")
    if turnover is not None:
        if turnover >= 50_000_000:
            score += 5
        elif turnover >= 20_000_000:
            score += 3
        elif turnover >= 10_000_000:
            score += 1

    # Price stability: penalise an abnormal recent gap.
    gap_flag = str(row.get("abnormal_gap", "")).strip().lower()
    if gap_flag in {"no", "false", "0"}:
        score += 5
    elif gap_flag in {"yes", "true", "1"}:
        score += 0

    return score


if __name__ == "__main__":
    print("Risk scoring module ready. Import calculate_risk_score() to score a stock.")
