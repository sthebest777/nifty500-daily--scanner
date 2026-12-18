"""Paper-only swing trading engine. Never sends broker orders."""
from __future__ import annotations

import json
import math
from pathlib import Path
from datetime import date
import pandas as pd

INITIAL_CAPITAL = 100_000.0
RISK_FRACTION = 0.01
MAX_OPEN_POSITIONS = 5
MAX_HOLDING_SESSIONS = 20
ATR_MULTIPLE_FOR_STOP = 2.0
REWARD_R_MULTIPLE = 2.0
ESTIMATED_COST_RATE_PER_SIDE = 0.001  # 0.10% estimate; adjust to actual broker/statutory costs.


def calculate_quantity(equity: float, cash: float, entry_price: float,
                       stop_distance: float, risk_fraction: float = RISK_FRACTION,
                       cost_rate: float = ESTIMATED_COST_RATE_PER_SIDE) -> int:
    """Size so planned loss at stop is <= risk_fraction of equity, subject to cash."""
    values = (equity, cash, entry_price, stop_distance, risk_fraction, cost_rate)
    if any(not math.isfinite(float(v)) for v in values):
        return 0
    if equity <= 0 or cash <= 0 or entry_price <= 0 or stop_distance <= 0:
        return 0
    risk_budget = equity * risk_fraction
    estimated_round_trip_cost_per_share = (entry_price + max(entry_price - stop_distance, 0.0)) * cost_rate
    risk_per_share = stop_distance + estimated_round_trip_cost_per_share
    risk_qty = math.floor(risk_budget / risk_per_share)
    cash_qty = math.floor(cash / (entry_price * (1.0 + cost_rate)))
    return max(0, min(risk_qty, cash_qty))


def resolve_exit(open_price: float, high: float, low: float, close: float,
                 stop_price: float, target_price: float):
    """Return (exit_price, reason); if both barriers hit intraday, assume stop first."""
    if open_price <= stop_price:
        return float(open_price), "STOP_LOSS_GAP"
    if open_price >= target_price:
        return float(open_price), "TARGET_GAP"
    if low <= stop_price and high >= target_price:
        return float(stop_price), "STOP_LOSS_BOTH_HIT"
    if low <= stop_price:
        return float(stop_price), "STOP_LOSS"
    if high >= target_price:
        return float(target_price), "TARGET"
    return None, None


def _empty_state():
    return {
        "version": 1,
        "initial_capital": INITIAL_CAPITAL,
        "cash": INITIAL_CAPITAL,
        "positions": [],
        "pending_entries": [],
        "closed_trades": [],
        "processed_signal_keys": [],
        "last_processed_date": None,
    }


def _load_state(path: Path):
    if not path.exists():
        return _empty_state()
    state = json.loads(path.read_text(encoding="utf-8"))
    if state.get("version") != 1:
        raise RuntimeError("Unsupported paper-trading state version; preserve the file and investigate before continuing.")
    return state


def _atr_for_symbol(prices: pd.DataFrame, symbol: str, signal_date: str):
    frame = prices[(prices["symbol"] == symbol) & (prices["date"] <= signal_date)].sort_values("date").copy()
    if len(frame) < 15:
        return None
    previous_close = frame["close"].shift(1)
    true_range = pd.concat([
        frame["high"] - frame["low"],
        (frame["high"] - previous_close).abs(),
        (frame["low"] - previous_close).abs(),
    ], axis=1).max(axis=1)
    value = true_range.tail(14).mean()
    return float(value) if pd.notna(value) and value > 0 else None


def run_paper_engine(signals: pd.DataFrame, prices: pd.DataFrame,
                     state_path="paper_trading/state.json",
                     output_dir="."):
    required_signals = {"signal", "symbol", "date"}
    required_prices = {"date", "symbol", "open", "high", "low", "close"}
    if not required_signals.issubset(signals.columns):
        raise RuntimeError(f"daily_signals.csv missing columns: {sorted(required_signals - set(signals.columns))}")
    if not required_prices.issubset(prices.columns):
        raise RuntimeError(f"Price history missing columns: {sorted(required_prices - set(prices.columns))}")
    if prices.empty:
        raise RuntimeError("No NSE price history available for paper trading.")

    signals = signals.copy()
    prices = prices.copy()
    signals["symbol"] = signals["symbol"].astype(str).str.strip()
    prices["symbol"] = prices["symbol"].astype(str).str.strip()
    prices["date"] = pd.to_datetime(prices["date"]).dt.strftime("%Y-%m-%d")
    signals["date"] = pd.to_datetime(signals["date"]).dt.strftime("%Y-%m-%d")
    for col in ["open", "high", "low", "close"]:
        prices[col] = pd.to_numeric(prices[col], errors="coerce")
    prices = prices.dropna(subset=["open", "high", "low", "close"])
    latest_date = prices["date"].max()
    latest = prices[prices["date"] == latest_date].set_index("symbol", drop=False)
    state_file = Path(state_path)
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state = _load_state(state_file)
    events = []
    is_new_session = state.get("last_processed_date") != latest_date

    if is_new_session:
        # 1) Manage positions that were already open before this session.
        remaining_positions = []
        for position in state["positions"]:
            symbol = position["symbol"]
            if position["entry_date"] >= latest_date or symbol not in latest.index:
                remaining_positions.append(position)
                continue
            bar = latest.loc[symbol]
            if isinstance(bar, pd.DataFrame):
                bar = bar.iloc[-1]
            position["sessions_held"] = int(position.get("sessions_held", 0)) + 1
            exit_price, reason = resolve_exit(
                bar["open"], bar["high"], bar["low"], bar["close"],
                position["stop_price"], position["target_price"]
            )
            if exit_price is None and position["sessions_held"] >= MAX_HOLDING_SESSIONS:
                exit_price, reason = float(bar["close"]), "TIME_EXIT_20_SESSIONS"
            if exit_price is None:
                remaining_positions.append(position)
                continue
            qty = int(position["quantity"])
            exit_fee = qty * float(exit_price) * ESTIMATED_COST_RATE_PER_SIDE
            pnl = qty * (float(exit_price) - float(position["entry_price"])) - float(position["entry_fee"]) - exit_fee
            state["cash"] += qty * float(exit_price) - exit_fee
            trade = {
                "symbol": symbol, "signal_date": position["signal_date"],
                "entry_date": position["entry_date"], "exit_date": latest_date,
                "quantity": qty, "entry_price": round(float(position["entry_price"]), 2),
                "exit_price": round(float(exit_price), 2), "reason": reason,
                "sessions_held": position["sessions_held"],
                "entry_fee": round(float(position["entry_fee"]), 2),
                "exit_fee": round(exit_fee, 2), "net_pnl": round(pnl, 2),
            }
            state["closed_trades"].append(trade)
            events.append(f"EXIT {symbol}: {reason}, net P&L ₹{pnl:,.2f}")
        state["positions"] = remaining_positions

        # 2) Execute pending BUYs at today's open, never at the signal-day close.
        still_pending = []
        for pending in state["pending_entries"]:
            symbol = pending["symbol"]
            if pending["signal_date"] >= latest_date:
                still_pending.append(pending)
                continue
            age_days = (date.fromisoformat(latest_date) - date.fromisoformat(pending["signal_date"])).days
            if age_days > 7:
                events.append(f"EXPIRED {symbol}: pending signal older than 7 calendar days")
                continue
            if symbol not in latest.index:
                still_pending.append(pending)
                continue
            if any(p["symbol"] == symbol for p in state["positions"]):
                continue
            if len(state["positions"]) >= MAX_OPEN_POSITIONS:
                still_pending.append(pending)
                continue
            bar = latest.loc[symbol]
            if isinstance(bar, pd.DataFrame):
                bar = bar.iloc[-1]
            entry = float(bar["open"])
            atr = float(pending["atr"])
            stop_distance = ATR_MULTIPLE_FOR_STOP * atr
            if entry <= 0 or stop_distance <= 0 or entry - stop_distance <= 0:
                events.append(f"SKIPPED {symbol}: invalid entry/stop price")
                continue
            equity_now = float(state["cash"])
            for pos in state["positions"]:
                mark = float(latest.loc[pos["symbol"], "close"]) if pos["symbol"] in latest.index else float(pos["entry_price"])
                equity_now += int(pos["quantity"]) * mark
            qty = calculate_quantity(equity_now, float(state["cash"]), entry, stop_distance)
            if qty < 1:
                events.append(f"SKIPPED {symbol}: insufficient cash or risk budget for one share")
                continue
            notional = qty * entry
            entry_fee = notional * ESTIMATED_COST_RATE_PER_SIDE
            total_cost = notional + entry_fee
            if total_cost > float(state["cash"]):
                events.append(f"SKIPPED {symbol}: cash check failed")
                continue
            stop = entry - stop_distance
            target = entry + (stop_distance * REWARD_R_MULTIPLE)
            state["cash"] -= total_cost
            state["positions"].append({
                "symbol": symbol, "signal_date": pending["signal_date"],
                "entry_date": latest_date, "entry_price": round(entry, 4),
                "quantity": int(qty), "stop_price": round(stop, 4),
                "target_price": round(target, 4), "atr_at_signal": round(atr, 4),
                "entry_fee": round(entry_fee, 2), "sessions_held": 0,
            })
            events.append(f"ENTRY {symbol}: {qty} shares at ₹{entry:.2f}; SL ₹{stop:.2f}; target ₹{target:.2f}")
        state["pending_entries"] = still_pending

        # 2b) Also evaluate the entry session's OHLC range. The position is
        # entered at the open, so the day's subsequent high/low can trigger it.
        same_day_remaining = []
        for position in state["positions"]:
            if position["entry_date"] != latest_date:
                same_day_remaining.append(position)
                continue
            symbol = position["symbol"]
            if symbol not in latest.index:
                same_day_remaining.append(position)
                continue
            bar = latest.loc[symbol]
            if isinstance(bar, pd.DataFrame):
                bar = bar.iloc[-1]
            exit_price, reason = resolve_exit(
                bar["open"], bar["high"], bar["low"], bar["close"],
                position["stop_price"], position["target_price"]
            )
            if exit_price is None:
                same_day_remaining.append(position)
                continue
            qty = int(position["quantity"])
            exit_fee = qty * float(exit_price) * ESTIMATED_COST_RATE_PER_SIDE
            pnl = qty * (float(exit_price) - float(position["entry_price"])) - float(position["entry_fee"]) - exit_fee
            state["cash"] += qty * float(exit_price) - exit_fee
            state["closed_trades"].append({
                "symbol": symbol, "signal_date": position["signal_date"],
                "entry_date": position["entry_date"], "exit_date": latest_date,
                "quantity": qty, "entry_price": round(float(position["entry_price"]), 2),
                "exit_price": round(float(exit_price), 2), "reason": reason,
                "sessions_held": 0, "entry_fee": round(float(position["entry_fee"]), 2),
                "exit_fee": round(exit_fee, 2), "net_pnl": round(pnl, 2),
            })
            events.append(f"ENTRY-DAY EXIT {symbol}: {reason}, net P&L ₹{pnl:,.2f}")
        state["positions"] = same_day_remaining

        # 3) Queue today's BUY signals for the next available session.
        todays_buys = signals[(signals["signal"].astype(str).str.upper() == "BUY") &
                              (signals["date"] == latest_date)].sort_values("symbol")
        for _, row in todays_buys.iterrows():
            symbol = str(row["symbol"])
            key = f"{latest_date}:{symbol}"
            if key in state["processed_signal_keys"]:
                continue
            state["processed_signal_keys"].append(key)
            if any(p["symbol"] == symbol for p in state["positions"]) or any(
                p["symbol"] == symbol for p in state["pending_entries"]
            ):
                continue
            atr = _atr_for_symbol(prices, symbol, latest_date)
            if atr is None:
                events.append(f"NOT QUEUED {symbol}: insufficient history for ATR(14)")
                continue
            state["pending_entries"].append({
                "symbol": symbol, "signal_date": latest_date, "signal_close": float(row.get("close", 0) or 0),
                "atr": atr,
            })
            events.append(f"QUEUED {symbol}: BUY signal; awaiting next session open")

        state["last_processed_date"] = latest_date

    # Mark-to-market snapshot.
    open_rows = []
    market_value = 0.0
    unrealised = 0.0
    for pos in state["positions"]:
        symbol = pos["symbol"]
        mark = float(latest.loc[symbol, "close"]) if symbol in latest.index else float(pos["entry_price"])
        value = int(pos["quantity"]) * mark
        pnl = int(pos["quantity"]) * (mark - float(pos["entry_price"])) - float(pos["entry_fee"])
        market_value += value
        unrealised += pnl
        open_rows.append({
            **pos, "last_price": round(mark, 2), "market_value": round(value, 2),
            "unrealised_pnl_est": round(pnl, 2),
        })
    equity = float(state["cash"]) + market_value
    realised = sum(float(t["net_pnl"]) for t in state["closed_trades"])
    report = {
        "date": latest_date, "initial_capital": float(state["initial_capital"]),
        "cash": round(float(state["cash"]), 2), "market_value": round(market_value, 2),
        "equity": round(equity, 2), "realised_pnl": round(realised, 2),
        "unrealised_pnl_est": round(unrealised, 2),
        "open_positions": len(state["positions"]), "pending_entries": len(state["pending_entries"]),
        "closed_trades": len(state["closed_trades"]), "events": events,
    }
    state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(open_rows).to_csv(out / "paper_positions.csv", index=False)
    pd.DataFrame(state["closed_trades"]).to_csv(out / "paper_trades.csv", index=False)
    (out / "paper_portfolio_report.md").write_text(
        "# Nifty 500 Swing Paper Portfolio\n\n"
        f"- Data date: **{latest_date}**\n"
        f"- Initial virtual capital: **₹{state['initial_capital']:,.2f}**\n"
        f"- Cash: **₹{report['cash']:,.2f}**\n"
        f"- Open position market value: **₹{report['market_value']:,.2f}**\n"
        f"- Portfolio equity: **₹{report['equity']:,.2f}**\n"
        f"- Realised net P&L: **₹{report['realised_pnl']:,.2f}**\n"
        f"- Estimated unrealised P&L: **₹{report['unrealised_pnl_est']:,.2f}**\n"
        f"- Open positions: **{report['open_positions']}/{MAX_OPEN_POSITIONS}**\n"
        f"- Pending next-session entries: **{report['pending_entries']}**\n"
        f"- Closed trades: **{report['closed_trades']}**\n\n"
        "## Session events\n\n" + ("\n".join(f"- {e}" for e in events) if events else "- No new simulated orders or exits.") +
        "\n\n## Rules and assumptions\n\n"
        "- BUY signals are queued after the signal session and entered no earlier than the next available session open.\n"
        "- Initial stop = 2 × ATR(14); target = 2R; time exit after 20 subsequent trading sessions.\n"
        "- If stop and target are both touched in one daily candle, stop-loss is assumed first.\n"
        "- Estimated transaction cost is 0.10% per side; this is an approximation, not a broker fee quote.\n"
        "- No real broker orders are placed. Daily-bar simulation cannot model intraday execution, liquidity or slippage precisely.\n",
        encoding="utf-8",
    )
    (out / "paper_portfolio_summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
