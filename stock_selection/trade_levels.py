from math import floor


DEFAULT_VIRTUAL_CAPITAL = 100_000
DEFAULT_RISK_PER_TRADE_PCT = 1.0
DEFAULT_MAX_HOLDING_SESSIONS = 20


def calculate_trade_levels(
    entry_price,
    stop_price,
    virtual_capital=DEFAULT_VIRTUAL_CAPITAL,
    risk_per_trade_pct=DEFAULT_RISK_PER_TRADE_PCT,
    reward_risk_ratio=2.0,
):
    """Calculate paper-trade size and levels; never places a real order.

    Share quantity is limited by both the per-trade risk budget and
    available virtual capital. Returns None for invalid trade inputs.
    """
    try:
        entry = float(entry_price)
        stop = float(stop_price)
        capital = float(virtual_capital)
        risk_pct = float(risk_per_trade_pct)
        rr = float(reward_risk_ratio)
    except (TypeError, ValueError):
        return None

    if entry <= 0 or stop <= 0 or capital <= 0 or risk_pct <= 0 or rr <= 0:
        return None
    if stop >= entry:
        return None

    risk_per_share = entry - stop
    risk_budget = capital * risk_pct / 100.0
    shares_by_risk = floor(risk_budget / risk_per_share)
    shares_by_capital = floor(capital / entry)
    quantity = min(shares_by_risk, shares_by_capital)

    if quantity <= 0:
        return None

    target = entry + (risk_per_share * rr)
    return {
        "entry_price": round(entry, 2),
        "stop_price": round(stop, 2),
        "target_price": round(target, 2),
        "quantity": quantity,
        "position_value": round(quantity * entry, 2),
        "risk_amount": round(quantity * risk_per_share, 2),
        "risk_budget": round(risk_budget, 2),
        "reward_risk_ratio": rr,
        "max_holding_sessions": DEFAULT_MAX_HOLDING_SESSIONS,
        "mode": "PAPER ONLY",
    }


if __name__ == "__main__":
    example = calculate_trade_levels(500, 480)
    print(example if example else "Invalid trade inputs")
