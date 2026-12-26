"""Independent NSE swing-breakout signal rules. Simulation only; no broker integration."""
from __future__ import annotations

import math
import pandas as pd

CAPITAL = 100_000.0
RISK_FRACTION = 0.0075
MAX_POSITION_FRACTION = 0.20
MAX_OPEN_POSITIONS = 5
MAX_HOLDING_SESSIONS = 20
MIN_HOLDING_SESSIONS = 2
MAX_STOP_DISTANCE = 0.07
MAX_ENTRY_GAP = 0.03
MIN_AVG_TRADED_VALUE = 50_000_000.0  # ₹5 crore
ESTIMATED_COST_RATE = 0.001  # 0.10% per side estimate; not broker-specific.
MIN_VOLUME_RATIO = 1.5
RSI_MIN = 55
RSI_MAX = 70
TARGET_R_MULTIPLE = 2.0


def _rsi(close: pd.Series, period: int = 14) -> pd.Series:
    change = close.diff()
    gain = change.clip(lower=0).rolling(period).mean()
    loss = (-change.clip(upper=0)).rolling(period).mean()
    rs = gain / loss.replace(0, float("nan"))
    result = 100 - (100 / (1 + rs))
    return result.where(loss.ne(0), 100).fillna(50)


def add_indicators(history: pd.DataFrame) -> pd.DataFrame:
    """Add indicators using only current/prior completed daily bars."""
    required = {"date", "open", "high", "low", "close", "volume"}
    missing = required - set(history.columns)
    if missing:
        raise ValueError(f"Missing OHLCV columns: {sorted(missing)}")
    df = history.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").drop_duplicates("date").reset_index(drop=True)
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if df[list(required - {"date"})].isna().any().any():
        raise ValueError("OHLCV data contains missing or non-numeric values.")
    for period in (10, 21, 50, 200):
        df[f"sma{period}"] = df["close"].rolling(period).mean()
    # Exclude today's bar from both breakout threshold and average-volume baseline.
    df["prior_high20"] = df["high"].shift(1).rolling(20).max()
    df["avg_volume20"] = df["volume"].shift(1).rolling(20).mean()
    df["volume_ratio"] = df["volume"] / df["avg_volume20"]
    df["rsi14"] = _rsi(df["close"])
    df["avg_traded_value20"] = (df["close"] * df["volume"]).shift(1).rolling(20).mean()
    return df


def _benchmark_metrics(benchmark: pd.DataFrame | pd.Series, signal_date):
    if isinstance(benchmark, pd.Series):
        close = benchmark.copy()
    else:
        if "close" not in benchmark.columns:
            raise ValueError("Benchmark data must contain a close column.")
        close = benchmark.set_index(pd.to_datetime(benchmark["date"]))["close"]
    close.index = pd.to_datetime(close.index)
    close = pd.to_numeric(close, errors="coerce").sort_index().dropna()
    close = close.loc[:pd.Timestamp(signal_date)]
    if len(close) < 200:
        raise ValueError("At least 200 completed benchmark sessions are required.")
    return float(close.iloc[-1]), float(close.rolling(50).mean().iloc[-1]), float(close.rolling(200).mean().iloc[-1]), float(close.iloc[-1] / close.iloc[-21] - 1)


def fundamental_score(fundamentals: dict | None) -> tuple[int, bool]:
    """Score six disclosed fundamental checks; missing data is never assumed positive."""
    if not fundamentals:
        return 0, False
    checks = [
        float(fundamentals.get("sales_growth_yoy", -999)) > 10,
        float(fundamentals.get("profit_growth_yoy", -999)) > 15,
        float(fundamentals.get("roe", -999)) > 15,
        float(fundamentals.get("roce", -999)) > 15,
        0 <= float(fundamentals.get("debt_equity", 999)) < 0.5,
        bool(fundamentals.get("operating_cash_flow_positive", False)),
    ]
    return round(15 * sum(checks) / len(checks)), True


def evaluate_precomputed(row: pd.Series, prior_close20: float, benchmark_metrics: tuple[float, float, float, float], fundamentals: dict | None = None) -> dict:
    """Evaluate one precomputed indicator row; no historical rolling work is repeated."""
    idx_close, idx_sma50, idx_sma200, index_return20 = benchmark_metrics
    stock_return20 = float(row["close"] / prior_close20 - 1)
    relative_strength20 = stock_return20 - index_return20
    stop = float(row["sma21"]) if pd.notna(row["sma21"]) else 0.0
    stop_distance = (float(row["close"]) - stop) / float(row["close"]) if stop > 0 else float("inf")
    fundamental_points, fundamentals_available = fundamental_score(fundamentals)
    breakout = bool(pd.notna(row["prior_high20"]) and row["close"] > row["prior_high20"])
    trend = bool(row["close"] > row["sma50"] > row["sma200"] and row["sma10"] > row["sma21"])
    volume_ok = bool(pd.notna(row["volume_ratio"]) and row["volume_ratio"] >= MIN_VOLUME_RATIO)
    rsi_ok = bool(RSI_MIN <= row["rsi14"] <= RSI_MAX)
    relative_strength_ok = relative_strength20 > 0
    liquidity_ok = bool(pd.notna(row["avg_traded_value20"]) and row["avg_traded_value20"] >= MIN_AVG_TRADED_VALUE)
    market_blocked = idx_close < idx_sma200
    market_caution = idx_close < idx_sma50
    stop_ok = 0 < stop_distance <= MAX_STOP_DISTANCE
    momentum_points = 25 if relative_strength_ok else 0
    breakout_points = 25 if breakout else 0
    trend_points = 20 if trend else 0
    volume_points = 10 if volume_ok else 0
    risk_liquidity_points = 5 if liquidity_ok and stop_ok else 0
    score = momentum_points + breakout_points + trend_points + fundamental_points + volume_points + risk_liquidity_points
    if market_caution and not market_blocked:
        score = max(0, score - 10)
    eligible = all([breakout, trend, volume_ok, rsi_ok, relative_strength_ok, liquidity_ok, stop_ok]) and not market_blocked
    classification = "BUY_CANDIDATE" if eligible and score >= 70 else ("WATCHLIST" if score >= 60 else "NO_ACTION")
    reasons = []
    for passed, label in [
        (breakout, "20-session closing breakout"),
        (trend, "uptrend confirmed: close > 50 DMA > 200 DMA and 10 DMA > 21 DMA"),
        (volume_ok, f"volume >= {MIN_VOLUME_RATIO:g}x previous 20-session average"),
        (rsi_ok, f"RSI between {RSI_MIN} and {RSI_MAX}"),
        (relative_strength_ok, "20-session relative strength versus Nifty 500 is positive"),
        (liquidity_ok, "average traded value >= ₹5 crore"),
        (stop_ok, "21 DMA stop is within 7% of signal close"),
    ]:
        if passed: reasons.append(label)
    if market_blocked: reasons.append("market filter blocked: Nifty 500 below its 200 DMA")
    if market_caution: reasons.append("caution: Nifty 500 below its 50 DMA; score reduced")
    if not fundamentals_available: reasons.append("fundamental data unavailable; fundamental score is zero")
    return {"date": pd.Timestamp(row["date"]).date().isoformat(), "signal": classification,
        "score": int(score), "fundamental_score": fundamental_points, "fundamentals_available": fundamentals_available,
        "close": round(float(row["close"]),2), "prior_high20": round(float(row["prior_high20"]),2) if pd.notna(row["prior_high20"]) else None,
        "volume_ratio": round(float(row["volume_ratio"]),2) if pd.notna(row["volume_ratio"]) else None,
        "rsi14": round(float(row["rsi14"]),2), "relative_strength20": round(relative_strength20,4),
        "stop_price": round(stop,2), "stop_distance_pct": round(stop_distance*100,2),
        "market_caution": market_caution, "market_blocked": market_blocked, "reasons": reasons}


def evaluate_latest(history: pd.DataFrame, benchmark: pd.DataFrame | pd.Series,
                    fundamentals: dict | None = None) -> dict:
    """Evaluate the latest completed daily bar and return a ranked candidate record."""
    df = add_indicators(history)
    if len(df) < 200:
        raise ValueError("At least 200 completed stock sessions are required.")
    row = df.iloc[-1]
    idx_close, idx_sma50, idx_sma200, index_return20 = _benchmark_metrics(benchmark, row["date"])
    stock_return20 = float(row["close"] / df.iloc[-21]["close"] - 1)
    relative_strength20 = stock_return20 - index_return20
    stop = float(row["sma21"]) if pd.notna(row["sma21"]) else 0.0
    stop_distance = (float(row["close"]) - stop) / float(row["close"]) if stop > 0 else float("inf")
    fundamental_points, fundamentals_available = fundamental_score(fundamentals)

    breakout = bool(pd.notna(row["prior_high20"]) and row["close"] > row["prior_high20"])
    trend = bool(row["close"] > row["sma50"] > row["sma200"] and row["sma10"] > row["sma21"])
    volume_ok = bool(pd.notna(row["volume_ratio"]) and row["volume_ratio"] >= MIN_VOLUME_RATIO)
    rsi_ok = bool(RSI_MIN <= row["rsi14"] <= RSI_MAX)
    relative_strength_ok = relative_strength20 > 0
    liquidity_ok = bool(pd.notna(row["avg_traded_value20"]) and row["avg_traded_value20"] >= MIN_AVG_TRADED_VALUE)
    market_blocked = idx_close < idx_sma200
    market_caution = idx_close < idx_sma50
    stop_ok = 0 < stop_distance <= MAX_STOP_DISTANCE

    momentum_points = 25 if relative_strength_ok else 0
    breakout_points = 25 if breakout else 0
    trend_points = 20 if trend else 0
    volume_points = 10 if volume_ok else 0
    risk_liquidity_points = 5 if liquidity_ok and stop_ok else 0
    score = momentum_points + breakout_points + trend_points + fundamental_points + volume_points + risk_liquidity_points
    if market_caution and not market_blocked:
        score = max(0, score - 10)

    eligible = all([breakout, trend, volume_ok, rsi_ok, relative_strength_ok,
                    liquidity_ok, stop_ok]) and not market_blocked
    classification = "BUY_CANDIDATE" if eligible and score >= 70 else ("WATCHLIST" if score >= 60 else "NO_ACTION")
    reasons = []
    for passed, label in [
        (breakout, "20-session closing breakout"),
        (trend, "uptrend confirmed: close > 50 DMA > 200 DMA and 10 DMA > 21 DMA"),
        (volume_ok, "volume >= 1.5x previous 20-session average"),
        (rsi_ok, "RSI between 55 and 70"),
        (relative_strength_ok, "20-session relative strength versus Nifty 500 is positive"),
        (liquidity_ok, "average traded value >= ₹5 crore"),
        (stop_ok, "21 DMA stop is within 7% of signal close"),
    ]:
        if passed:
            reasons.append(label)
    if market_blocked:
        reasons.append("market filter blocked: Nifty 500 below its 200 DMA")
    if market_caution:
        reasons.append("caution: Nifty 500 below its 50 DMA; score reduced")
    if not fundamentals_available:
        reasons.append("fundamental data unavailable; fundamental score is zero")
    return {
        "date": row["date"].date().isoformat(),
        "signal": classification,
        "score": int(score),
        "fundamental_score": fundamental_points,
        "fundamentals_available": fundamentals_available,
        "close": round(float(row["close"]), 2),
        "prior_high20": round(float(row["prior_high20"]), 2) if pd.notna(row["prior_high20"]) else None,
        "volume_ratio": round(float(row["volume_ratio"]), 2) if pd.notna(row["volume_ratio"]) else None,
        "rsi14": round(float(row["rsi14"]), 2),
        "relative_strength20": round(relative_strength20, 4),
        "stop_price": round(stop, 2),
        "stop_distance_pct": round(stop_distance * 100, 2),
        "market_caution": market_caution,
        "market_blocked": market_blocked,
        "reasons": reasons,
    }


def validate_next_session_entry(signal_close: float, next_open: float, stop_price: float) -> tuple[bool, str]:
    """Reject gap-chasing entries and stops wider than the configured risk limit."""
    if min(signal_close, next_open, stop_price) <= 0:
        return False, "invalid price"
    if next_open <= stop_price:
        return False, "next open is at/below stop"
    if (next_open / signal_close) - 1 > MAX_ENTRY_GAP:
        return False, "opening gap exceeds 3%; skip rather than chase"
    if (next_open - stop_price) / next_open > MAX_STOP_DISTANCE:
        return False, "entry-to-stop distance exceeds 7%"
    return True, "entry accepted for paper simulation"


def calculate_position_size(entry: float, stop: float, cash: float = CAPITAL,
                            capital: float = CAPITAL) -> int:
    """Risk-size to 0.75% capital, capped at 20% capital allocation and available cash."""
    if not all(math.isfinite(x) for x in (entry, stop, cash, capital)) or entry <= stop or stop <= 0:
        return 0
    risk_budget = capital * RISK_FRACTION
    allocation_cap = capital * MAX_POSITION_FRACTION
    by_risk = math.floor(risk_budget / (entry - stop))
    by_allocation = math.floor(allocation_cap / entry)
    by_cash = math.floor(cash / (entry * (1 + ESTIMATED_COST_RATE)))
    return max(0, min(by_risk, by_allocation, by_cash))
