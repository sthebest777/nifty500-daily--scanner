"""Manual next-session paper signal generation; never sends broker orders."""
from __future__ import annotations
import json
from pathlib import Path
import pandas as pd
from options_strategy import Config, build_signals, _select_contract


def generate_paper_signal(spot: pd.DataFrame, options: pd.DataFrame, cfg: Config | None = None):
    cfg = cfg or Config()
    signals = build_signals(spot)
    if signals.empty:
        return {"status": "NO_DATA"}
    latest = signals.iloc[-1]
    direction = latest["signal"]
    result = {"status": "NO_SIGNAL", "signal_date": latest["date"], "underlying_close": float(latest["close"])}
    if direction not in ("CE", "PE"):
        return result
    chain = options[options["date"] == latest["date"]].copy()
    contract = _select_contract(chain, latest["date"], None, direction, float(latest["close"]), cfg)
    if contract is None:
        return {"status": "SIGNAL_BUT_NO_ELIGIBLE_CONTRACT", **result, "direction": direction}
    premium = float(contract["close"])
    lot = int(contract["lot_size"])
    risk_per_lot = premium * lot * cfg.stop_fraction
    allocation_per_lot = premium * lot
    lots = min(int(cfg.risk_per_trade // risk_per_lot), int(cfg.max_premium_allocation // allocation_per_lot)) if risk_per_lot > 0 and allocation_per_lot > 0 else 0
    if lots < 1 or premium < cfg.min_premium or premium > cfg.max_premium or float(contract["volume"]) <= 0 or float(contract["open_interest"]) <= 0:
        return {"status": "SIGNAL_BUT_POSITION_SIZE_OR_LIQUIDITY_FAILED", **result, "direction": direction}
    return {
        "status": "PAPER_WATCH_NEXT_SESSION",
        "signal_date": str(latest["date"].date()),
        "underlying_close": float(latest["close"]),
        "direction": direction,
        "expiry": str(contract["expiry"].date()),
        "strike": float(contract["strike"]),
        "option_type": direction,
        "reference_option_close": premium,
        "max_entry_premium_after_3pct_gap": round(premium * 1.03, 2),
        "lot_size": lot,
        "suggested_lots": lots,
        "quantity": lots * lot,
        "estimated_premium_debit": round(premium * lots * lot, 2),
        "estimated_risk_at_30pct_stop": round(risk_per_lot * lots, 2),
        "stop_fraction": cfg.stop_fraction,
        "target_r": cfg.target_r,
        "max_holding_sessions": cfg.max_holding_sessions,
        "instruction": "Manual paper watch only. Confirm next-session option open; skip if it exceeds the 3% premium gap limit. No order is placed.",
    }


def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--spot", required=True)
    p.add_argument("--options", required=True)
    p.add_argument("--output", default="derivatives/paper_signal.json")
    a = p.parse_args()
    spot = pd.read_csv(a.spot, parse_dates=["date"])
    options = pd.read_csv(a.options, parse_dates=["date", "expiry"])
    result = generate_paper_signal(spot, options)
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    Path(a.output).write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
