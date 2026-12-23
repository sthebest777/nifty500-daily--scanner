def calculate_technical_score(row):
    """Return a provisional technical score out of 50.

    Expected fields:
      close, sma10, sma21, relative_strength_pct,
      breakout_20d, volume_ratio, rsi
    Missing or invalid values receive no points.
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

    close = number("close")
    sma10 = number("sma10")
    sma21 = number("sma21")

    # Trend confirmation: 15 points
    if close is not None and sma10 is not None and sma21 is not None:
        if sma10 > sma21 and close > sma10 and close > sma21:
            score += 15

    # Relative strength versus Nifty 50: 10 points
    relative_strength = number("relative_strength_pct")
    if relative_strength is not None:
        if relative_strength >= 5:
            score += 10
        elif relative_strength > 0:
            score += 5

    # 20-session breakout: 10 points
    if str(row.get("breakout_20d", "")).strip().lower() in {"yes", "true", "1"}:
        score += 10

    # Volume confirmation: 10 points
    volume_ratio = number("volume_ratio")
    if volume_ratio is not None:
        if volume_ratio >= 1.2:
            score += 10
        elif volume_ratio >= 1.0:
            score += 5

    # RSI quality: 5 points
    rsi = number("rsi")
    if rsi is not None:
        if 55 <= rsi <= 70:
            score += 5
        elif 50 <= rsi < 55 or 70 < rsi <= 75:
            score += 2

    return score


if __name__ == "__main__":
    print("Technical analysis module ready. Import calculate_technical_score() to score a stock.")
