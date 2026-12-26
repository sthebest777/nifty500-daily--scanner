"""Daily-bar, long-premium NIFTY options swing research engine. Paper only."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import json
import math
import pandas as pd


@dataclass
class Config:
    initial_capital: float = 100_000.0
    risk_per_trade: float = 1_000.0
    max_premium_allocation: float = 20_000.0
    max_positions: int = 2
    min_dte: int = 7
    max_dte: int = 35
    min_premium: float = 30.0
    max_premium: float = 500.0
    max_entry_gap_fraction: float = 0.03
    max_strike_distance_fraction: float = 0.05
    stop_fraction: float = 0.30
    target_r: float = 2.0
    max_holding_sessions: int = 10
    min_holding_sessions: int = 2
    cost_rate_per_side: float = 0.001
    slippage_rate_per_side: float = 0.001


def _date_series(s):
    return pd.to_datetime(s, errors="coerce").dt.normalize()


def load_inputs(spot_path: str | Path, options_path: str | Path):
    spot = pd.read_csv(spot_path)
    opt = pd.read_csv(options_path)
    required_spot = {"date", "close"}
    required_opt = {"date", "expiry", "strike", "option_type", "open", "high", "low", "close", "volume", "open_interest", "lot_size"}
    if not required_spot.issubset(spot.columns):
        raise ValueError(f"Spot file missing columns: {sorted(required_spot - set(spot.columns))}")
    if not required_opt.issubset(opt.columns):
        raise ValueError(f"Options file missing columns: {sorted(required_opt - set(opt.columns))}")
    spot["date"] = _date_series(spot["date"])
    opt["date"] = _date_series(opt["date"])
    opt["expiry"] = _date_series(opt["expiry"])
    for col in ["close"]:
        spot[col] = pd.to_numeric(spot[col], errors="coerce")
    for col in ["strike", "open", "high", "low", "close", "volume", "open_interest", "lot_size"]:
        opt[col] = pd.to_numeric(opt[col], errors="coerce")
    spot = spot.dropna(subset=["date", "close"]).sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
    opt = opt.dropna(subset=list(required_opt)).copy()
    opt["option_type"] = opt["option_type"].astype(str).str.upper().str.strip()
    opt = opt[opt["option_type"].isin(["CE", "PE"]) & (opt["lot_size"] > 0) & (opt["open"] > 0) & (opt["close"] >= 0)]
    opt = opt.sort_values(["date", "expiry", "strike", "option_type"]).drop_duplicates(["date", "expiry", "strike", "option_type"], keep="last").reset_index(drop=True)
    return spot, opt


def build_signals(spot: pd.DataFrame) -> pd.DataFrame:
    """Close-based breakout signal, shifted to be acted on next session only."""
    x = spot.sort_values("date").copy().reset_index(drop=True)
    x["ema20"] = x["close"].ewm(span=20, adjust=False, min_periods=20).mean()
    x["ema50"] = x["close"].ewm(span=50, adjust=False, min_periods=50).mean()
    prior_high = x["close"].shift(1).rolling(20, min_periods=20).max()
    prior_low = x["close"].shift(1).rolling(20, min_periods=20).min()
    x["signal"] = ""
    x.loc[(x["close"] > prior_high) & (x["ema20"] > x["ema50"]), "signal"] = "CE"
    x.loc[(x["close"] < prior_low) & (x["ema20"] < x["ema50"]), "signal"] = "PE"
    return x


def _select_contract(options, signal_date, expiry_date, option_type, spot_close, cfg):
    day = options[(options.date == signal_date) & (options.option_type == option_type)].copy()
    if day.empty:
        return None
    day["dte"] = (day["expiry"] - signal_date).dt.days
    day = day[(day["dte"] >= cfg.min_dte) & (day["dte"] <= cfg.max_dte)]
    # Only select contracts with actual trading activity and open interest on signal day.
    day = day[(day["volume"] > 0) & (day["open_interest"] > 0) & (day["close"] > 0)]
    if day.empty:
        return None
    # Select the nearest affordable OTM contract in the signal direction.
    if option_type == "CE":
        day = day[day["strike"] >= spot_close]
    else:
        day = day[day["strike"] <= spot_close]
    day["strike_distance"] = (day["strike"] - spot_close).abs() / spot_close
    day = day[day["strike_distance"] <= cfg.max_strike_distance_fraction]
    day = day[(day["close"] * day["lot_size"] * cfg.stop_fraction) <= cfg.risk_per_trade]
    day = day[(day["close"] >= cfg.min_premium) & (day["close"] <= cfg.max_premium)]
    if day.empty:
        return None
    day = day.sort_values(["strike_distance", "dte", "volume"], ascending=[True, True, False])
    return day.iloc[0]


def run_backtest(spot: pd.DataFrame, options: pd.DataFrame, cfg: Config | None = None):
    cfg = cfg or Config()
    signals = build_signals(spot)
    opt_by_date = {d: g.copy() for d, g in options.groupby("date")}
    spot_by_date = signals.set_index("date")
    dates = list(signals["date"])
    cash = cfg.initial_capital
    equity_curve = []
    trades, skipped = [], 0
    positions = []

    for i, day in enumerate(dates):
        todays = opt_by_date.get(day, pd.DataFrame())
        # Manage positions using only today's exact-contract bar.
        still_open = []
        for p in positions:
            bar = todays[(todays.expiry == p["expiry"]) & (todays.strike == p["strike"]) & (todays.option_type == p["option_type"])]
            if bar.empty:
                p["age"] += 1
                still_open.append(p)
                continue
            b = bar.iloc[0]
            p["age"] += 1
            stop = p["entry_price"] * (1 - cfg.stop_fraction)
            target = p["entry_price"] + cfg.target_r * (p["entry_price"] - stop)
            exit_price, reason = None, None
            if b["low"] <= stop:
                exit_price, reason = min(stop, float(b["open"])), "stop_loss"
            elif p["age"] >= cfg.min_holding_sessions and b["high"] >= target:
                exit_price, reason = target, "target"
            elif p["age"] >= cfg.max_holding_sessions:
                exit_price, reason = b["close"], "time_exit"
            elif day >= p["expiry"]:
                exit_price, reason = b["close"], "expiry_exit"
            if exit_price is None:
                p["last_close"] = float(b["close"])
                still_open.append(p)
            else:
                gross = (exit_price - p["entry_price"]) * p["quantity"]
                costs = (p["entry_price"] + exit_price) * p["quantity"] * (cfg.cost_rate_per_side + cfg.slippage_rate_per_side)
                pnl = gross - costs
                cash += p["entry_price"] * p["quantity"] + pnl
                trades.append({**p, "exit_date": day, "exit_price": exit_price, "exit_reason": reason, "gross_pnl": gross, "costs": costs, "net_pnl": pnl})
        positions = still_open

        # Entry decision uses signal formed on previous close; fills at today's open.
        if i > 0 and len(positions) < cfg.max_positions:
            prev = signals.iloc[i - 1]
            direction = prev["signal"]
            if direction in ("CE", "PE") and not any(p["option_type"] == direction for p in positions):
                contract = _select_contract(opt_by_date.get(dates[i - 1], pd.DataFrame()), dates[i - 1], None, direction, float(prev["close"]), cfg)
                # The contract must be the same listed contract on the execution date.
                if contract is None:
                    skipped += 1
                else:
                    exec_rows = todays[(todays.expiry == contract["expiry"]) & (todays.strike == contract["strike"]) & (todays.option_type == direction)]
                    if exec_rows.empty:
                        skipped += 1
                    else:
                        b = exec_rows.iloc[0]
                        entry = float(b["open"])
                        prior_option_close = float(contract["close"])
                        invalid_entry = (
                            float(b["volume"]) <= 0 or float(b["open_interest"]) <= 0 or entry <= 0
                            or entry > prior_option_close * (1 + cfg.max_entry_gap_fraction)
                        )
                        lot = int(b["lot_size"])
                        risk_per_lot = entry * lot * cfg.stop_fraction
                        alloc_per_lot = entry * lot
                        lots = min(math.floor(cfg.risk_per_trade / risk_per_lot), math.floor(cfg.max_premium_allocation / alloc_per_lot)) if risk_per_lot > 0 and alloc_per_lot > 0 and not invalid_entry else 0
                        qty = lots * lot
                        if lots < 1 or not (cfg.min_premium <= entry <= cfg.max_premium) or cash < entry * qty:
                            skipped += 1
                        else:
                            debit = entry * qty
                            cash -= debit
                            p = {"entry_date": day, "signal_date": dates[i-1], "option_type": direction, "expiry": contract["expiry"], "strike": float(contract["strike"]), "entry_price": entry, "quantity": qty, "lot_size": lot, "lots": lots, "age": 1, "last_close": entry}
                            # Entry is at the open; today's remaining range can hit the stop/target.
                            stop = entry * (1 - cfg.stop_fraction)
                            target = entry + cfg.target_r * (entry - stop)
                            # Swing target is not allowed on entry day; protective stop is always active.
                            immediate_exit = min(stop, float(b["open"])) if b["low"] <= stop else None
                            if immediate_exit is not None:
                                reason = "stop_loss" if immediate_exit == stop else "target"
                                gross = (immediate_exit - entry) * qty
                                costs = (entry + immediate_exit) * qty * (cfg.cost_rate_per_side + cfg.slippage_rate_per_side)
                                pnl = gross - costs
                                cash += debit + pnl
                                trades.append({**p, "exit_date": day, "exit_price": immediate_exit, "exit_reason": reason, "gross_pnl": gross, "costs": costs, "net_pnl": pnl})
                            else:
                                positions.append(p)
        mtm = cash + sum(p["last_close"] * p["quantity"] for p in positions)
        equity_curve.append({"date": day, "equity": mtm, "cash": cash, "open_positions": len(positions)})

    # Close remaining positions on their last observed exact-contract close, no future bars.
    for p in positions:
        rows = options[(options.expiry == p["expiry"]) & (options.strike == p["strike"]) & (options.option_type == p["option_type"]) & (options.date <= dates[-1])]
        if rows.empty:
            continue
        b = rows.sort_values("date").iloc[-1]
        exit_price = float(b["close"])
        gross = (exit_price - p["entry_price"]) * p["quantity"]
        costs = (p["entry_price"] + exit_price) * p["quantity"] * (cfg.cost_rate_per_side + cfg.slippage_rate_per_side)
        pnl = gross - costs
        trades.append({**p, "exit_date": b["date"], "exit_price": exit_price, "exit_reason": "end_of_data", "gross_pnl": gross, "costs": costs, "net_pnl": pnl})
        cash += p["entry_price"] * p["quantity"] + pnl

    t = pd.DataFrame(trades)
    e = pd.DataFrame(equity_curve)
    # Final row includes forced end-of-data liquidation costs.
    if not e.empty:
        e.loc[e.index[-1], "equity"] = cash
        peak = e["equity"].cummax()
        dd = (e["equity"] / peak - 1).min() * 100
    else:
        dd = 0.0
    gross_profit = t.loc[t.net_pnl > 0, "net_pnl"].sum() if not t.empty else 0.0
    gross_loss = -t.loc[t.net_pnl < 0, "net_pnl"].sum() if not t.empty else 0.0
    summary = {
        "initial_capital": cfg.initial_capital,
        "final_equity": float(cash),
        "net_pnl": float(t.net_pnl.sum()) if not t.empty else 0.0,
        "trades": int(len(t)),
        "win_rate_pct": float((t.net_pnl > 0).mean() * 100) if not t.empty else 0.0,
        "profit_factor": float(gross_profit / gross_loss) if gross_loss else None,
        "max_drawdown_pct": float(dd),
        "skipped_signals": int(skipped),
        "config": asdict(cfg),
    }
    return summary, t, e


def write_results(summary, trades, equity, output_dir):
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    trades.to_csv(out / "trades.csv", index=False)
    equity.to_csv(out / "equity_curve.csv", index=False)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
