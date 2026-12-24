"""Simulated NSE Nifty 500 swing-trading engine. Never places broker orders."""
from __future__ import annotations

import datetime as dt
import io
import json
import math
import os
import zipfile
from pathlib import Path

import pandas as pd
import requests

try:
    from .fundamentals_filter import load_pass_symbols
except ImportError:
    from fundamentals_filter import load_pass_symbols

ROOT = Path(__file__).resolve().parent
STATE_PATH = ROOT / "state.json"
SIGNALS_PATH = Path("daily_signals.csv")
REPORT_PATH = Path("paper_trading_report.md")
POSITIONS_PATH = Path("paper_positions.csv")
TRADES_PATH = Path("paper_trade_history.csv")

INITIAL_CAPITAL = 100_000.0
RISK_FRACTION = 0.01
MAX_OPEN_POSITIONS = 5
MAX_HOLDING_SESSIONS = 20
MIN_PROFIT_HOLD_SESSIONS = 2
MAX_CAPITAL_PER_POSITION = 0.20
ESTIMATED_COST_RATE = 0.001  # 0.10% per side estimate; replace with actual broker charges.
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept": "*/*",
    "Referer": "https://www.nseindia.com/",
}
BHAVCOPY_BASES = [
    "https://archives.nseindia.com/content/cm/",
    "https://nsearchives.nseindia.com/content/cm/",
]


def empty_state():
    return {
        "initial_capital": INITIAL_CAPITAL,
        "cash": INITIAL_CAPITAL,
        "open_positions": [],
        "pending_entries": [],
        "trades": [],
        "last_processed_date": None,
    }


def load_state():
    if not STATE_PATH.exists():
        return empty_state()
    state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    # Defensive defaults make state files forward-compatible.
    base = empty_state()
    base.update(state)
    return base


def save_state(state):
    STATE_PATH.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")


def download_bhavcopy(day: dt.date) -> pd.DataFrame:
    """Download one official NSE CM UDiFF bhavcopy with OHLC prices."""
    filename = f"BhavCopy_NSE_CM_0_0_0_{day:%Y%m%d}_F_0000.csv.zip"
    session = requests.Session()
    session.headers.update(HEADERS)
    errors = []
    for base in BHAVCOPY_BASES:
        try:
            response = session.get(base + filename, timeout=40)
            if response.status_code == 404:
                continue
            response.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                csv_names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
                if not csv_names:
                    raise RuntimeError("NSE bhavcopy ZIP contains no CSV file.")
                raw = pd.read_csv(archive.open(csv_names[0]))
            raw.columns = [str(c).strip() for c in raw.columns]
            required = {"TckrSymb", "SctySrs", "OpnPric", "HghPric", "LwPric", "ClsPric"}
            if not required.issubset(raw.columns):
                raise RuntimeError(f"Unexpected NSE bhavcopy columns: {list(raw.columns)}")
            raw = raw[raw["SctySrs"].astype(str).str.strip().eq("EQ")].copy()
            out = pd.DataFrame({
                "symbol": raw["TckrSymb"].astype(str).str.strip(),
                "open": pd.to_numeric(raw["OpnPric"], errors="coerce"),
                "high": pd.to_numeric(raw["HghPric"], errors="coerce"),
                "low": pd.to_numeric(raw["LwPric"], errors="coerce"),
                "close": pd.to_numeric(raw["ClsPric"], errors="coerce"),
            })
            return out.dropna().drop_duplicates("symbol").set_index("symbol", drop=False)
        except Exception as exc:
            errors.append(str(exc))
    raise RuntimeError(f"Could not retrieve NSE bhavcopy for {day}: {'; '.join(errors) or 'file not found'}")


def calculate_quantity(cash, entry, stop, risk_budget, capital_cap):
    """Risk-sized quantity, additionally capped by available cash and 20% capital allocation."""
    risk_per_share = entry - stop
    if not all(math.isfinite(x) for x in (cash, entry, stop, risk_budget, capital_cap)):
        return 0
    if entry <= 0 or risk_per_share <= 0:
        return 0
    by_risk = math.floor(risk_budget / risk_per_share)
    by_cash = math.floor(cash / (entry * (1 + ESTIMATED_COST_RATE)))
    by_allocation = math.floor(capital_cap / entry)
    return max(0, min(by_risk, by_cash, by_allocation))


def choose_exit(position, bar, sessions_held):
    """Return (price, reason) using conservative stop-first handling if both levels hit."""
    opn, high, low, close = (float(bar[k]) for k in ("open", "high", "low", "close"))
    stop, target = float(position["stop_price"]), float(position["target_price"])
    if opn <= stop:
        return opn, "STOP_GAP"
    if sessions_held >= MIN_PROFIT_HOLD_SESSIONS and opn >= target:
        return opn, "TARGET_GAP"
    stop_hit = low <= stop
    target_hit = high >= target and sessions_held >= MIN_PROFIT_HOLD_SESSIONS
    if stop_hit:  # Conservative assumption if both stop and target were touched.
        return stop, "STOP_LOSS"
    if target_hit:
        return target, "TARGET"
    if sessions_held >= MAX_HOLDING_SESSIONS:
        return close, "TIME_EXIT_20_SESSIONS"
    return None


def mark_to_market(state, bars, market_date):
    remaining = []
    for position in state["open_positions"]:
        symbol = position["symbol"]
        if symbol not in bars.index:
            remaining.append(position)
            continue
        bar = bars.loc[symbol]
        held = int(position.get("sessions_held", 0)) + 1
        position["sessions_held"] = held
        position["last_close"] = float(bar["close"])
        decision = choose_exit(position, bar, held)
        if decision is None:
            remaining.append(position)
            continue
        exit_price, reason = decision
        qty = int(position["quantity"])
        entry_price = float(position["entry_price"])
        buy_cost = entry_price * qty * ESTIMATED_COST_RATE
        sell_cost = exit_price * qty * ESTIMATED_COST_RATE
        gross = (exit_price - entry_price) * qty
        net = gross - buy_cost - sell_cost
        state["cash"] += exit_price * qty - sell_cost
        state["trades"].append({
            **position,
            "exit_date": market_date.isoformat(),
            "exit_price": round(exit_price, 2),
            "exit_reason": reason,
            "gross_pnl": round(gross, 2),
            "estimated_costs": round(buy_cost + sell_cost, 2),
            "net_pnl": round(net, 2),
        })
    state["open_positions"] = remaining


def fill_pending_entries(state, bars, market_date):
    still_pending = []
    for signal in state["pending_entries"]:
        if signal["signal_date"] >= market_date.isoformat():
            still_pending.append(signal)
            continue
        symbol = signal["symbol"]
        if symbol not in bars.index:
            print(f"SKIP {symbol}: missing NSE bhavcopy row on entry session.")
            continue
        if len(state["open_positions"]) >= MAX_OPEN_POSITIONS:
            print(f"SKIP {symbol}: maximum {MAX_OPEN_POSITIONS} open positions reached.")
            continue
        if any(p["symbol"] == symbol for p in state["open_positions"]):
            continue
        bar = bars.loc[symbol]
        entry = float(bar["open"])  # Next available NSE session open, never the signal-day close.
        stop = float(signal["dma21"])
        if entry <= stop or stop <= 0:
            print(f"SKIP {symbol}: next-session open ₹{entry:.2f} is not above 21-DMA stop ₹{stop:.2f}.")
            continue
        signal_close = float(signal.get("signal_close", 0))
        if signal_close <= 0 or (entry / signal_close) - 1 > 0.03:
            print(f"SKIP {symbol}: next-session opening gap exceeds 3%; no chasing.")
            continue
        if (entry - stop) / entry > 0.07:
            print(f"SKIP {symbol}: entry-to-stop distance exceeds 7%.")
            continue
        risk_budget = state["initial_capital"] * RISK_FRACTION
        capital_cap = state["initial_capital"] * MAX_CAPITAL_PER_POSITION
        qty = calculate_quantity(float(state["cash"]), entry, stop, risk_budget, capital_cap)
        if qty < 1:
            print(f"SKIP {symbol}: insufficient cash or risk-based quantity is zero.")
            continue
        buy_cost = entry * qty * ESTIMATED_COST_RATE
        state["cash"] -= entry * qty + buy_cost
        risk_per_share = entry - stop
        state["open_positions"].append({
            "symbol": symbol,
            "signal_date": signal["signal_date"],
            "entry_date": market_date.isoformat(),
            "entry_price": round(entry, 2),
            "quantity": int(qty),
            "stop_price": round(stop, 2),
            "target_price": round(entry + 2 * risk_per_share, 2),
            "sessions_held": 0,
            "last_close": round(float(bar["close"]), 2),
            "estimated_buy_cost": round(buy_cost, 2),
        })
        print(f"PAPER BUY {symbol}: {qty} shares at ₹{entry:.2f}; stop ₹{stop:.2f}; target ₹{entry + 2*risk_per_share:.2f}")
    state["pending_entries"] = still_pending


def queue_new_signals(state, signals, market_date, pass_symbols):
    buys = signals[signals["signal"].astype(str).str.upper().eq("BUY")]
    before = len(buys)
    buys = buys[buys["symbol"].astype(str).str.upper().isin(pass_symbols)]
    print(f"MCAPITAL fundamental gate: {len(buys)}/{before} technical BUY signals passed; snapshot 2026-12-23.")
    existing = {(p["symbol"], p["signal_date"]) for p in state["pending_entries"]}
    existing |= {(p["symbol"], p["signal_date"]) for p in state["open_positions"]}
    for trade in state["trades"]:
        existing.add((trade["symbol"], trade["signal_date"]))
    for _, row in buys.iterrows():
        symbol = str(row["symbol"]).strip()
        signal_date = str(row["date"])[:10]
        dma21 = pd.to_numeric(pd.Series([row.get("dma21")]), errors="coerce").iloc[0]
        if not symbol or pd.isna(dma21) or float(dma21) <= 0:
            continue
        if (symbol, signal_date) in existing:
            continue
        state["pending_entries"].append({
            "symbol": symbol,
            "signal_date": signal_date,
            "signal_close": float(row["close"]),
            "dma21": float(dma21),
        })
        existing.add((symbol, signal_date))


def write_outputs(state, market_date, bars):
    positions = state["open_positions"]
    position_rows = []
    unrealised = 0.0
    for p in positions:
        mark = float(bars.loc[p["symbol"], "close"]) if p["symbol"] in bars.index else float(p["last_close"])
        gross = (mark - float(p["entry_price"])) * int(p["quantity"])
        estimated = (float(p["entry_price"]) + mark) * int(p["quantity"]) * ESTIMATED_COST_RATE
        net = gross - estimated
        unrealised += net
        position_rows.append({**p, "mark_price": round(mark, 2), "unrealised_net_pnl": round(net, 2)})
    pd.DataFrame(position_rows).to_csv(POSITIONS_PATH, index=False)
    pd.DataFrame(state["trades"]).to_csv(TRADES_PATH, index=False)

    equity = float(state["cash"]) + sum(
        float((bars.loc[p["symbol"], "close"] if p["symbol"] in bars.index else p["last_close"])) * int(p["quantity"])
        for p in positions
    )
    realised = sum(float(t.get("net_pnl", 0)) for t in state["trades"])
    lines = [
        "# Nifty 500 Swing Paper-Trading Report", "",
        f"- NSE session: **{market_date.isoformat()}**",
        "- Mode: **SIMULATION ONLY — no broker orders are sent**",
        f"- Starting virtual capital: **₹{state['initial_capital']:,.2f}**",
        f"- Available cash: **₹{state['cash']:,.2f}**",
        f"- Estimated portfolio equity: **₹{equity:,.2f}**",
        f"- Realised net P&L: **₹{realised:,.2f}**",
        f"- Unrealised net P&L: **₹{unrealised:,.2f}**",
        f"- Open positions: **{len(positions)}/{MAX_OPEN_POSITIONS}**",
        f"- Pending next-session entries: **{len(state['pending_entries'])}**",
        f"- Risk budget per new trade: **₹{state['initial_capital'] * RISK_FRACTION:,.2f}**",
        f"- Maximum holding period: **{MAX_HOLDING_SESSIONS} sessions**",
        f"- Estimated transaction cost assumption: **{ESTIMATED_COST_RATE:.2%} per side** (illustrative, not broker-specific)",
        "", "## Open positions", ""
    ]
    if not position_rows:
        lines.append("No open positions.")
    else:
        for p in position_rows:
            lines.append(
                f"- **{p['symbol']}** — {p['quantity']} shares; entry ₹{p['entry_price']:.2f}; "
                f"mark ₹{p['mark_price']:.2f}; stop ₹{p['stop_price']:.2f}; target ₹{p['target_price']:.2f}; "
                f"held {p['sessions_held']} sessions; unrealised net P&L ₹{p['unrealised_net_pnl']:.2f}."
            )
    lines += ["", "## Recent closed trades", ""]
    if not state["trades"]:
        lines.append("No closed trades yet.")
    else:
        for t in state["trades"][-20:]:
            lines.append(
                f"- **{t['symbol']}** — {t['entry_date']} to {t['exit_date']}; "
                f"{t['exit_reason']}; net P&L ₹{t['net_pnl']:.2f}."
            )
    lines += ["", "## Simulation rules", "",
        "- BUY signals are queued after the signal-day close and considered for entry at the next available NSE session open.",
        "- Initial stop is the signal-day 21 DMA; target is 2 times the entry-to-stop risk.",
        "- Position size is limited by ₹1,000 risk, available cash and a 20% initial-capital allocation cap per stock.",
        "- Stop-loss is active immediately; profit target is eligible after two completed holding sessions.",
        "- If both stop and target are touched in one session, stop-loss is assumed first (conservative).",
        "- Positions are force-closed at the close after 20 sessions if no earlier exit occurs.",
        "- Missing symbols are skipped; this engine does not send live orders.",
        "",
        "**Caution:** Results are simulated. The 21-DMA stop, 2R target and illustrative cost estimate are assumptions to validate, not proven profitable rules."
    ]
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main():
    if not SIGNALS_PATH.exists():
        raise FileNotFoundError("daily_signals.csv not found. Run scanner.py before the paper engine.")
    signals = pd.read_csv(SIGNALS_PATH)
    required = {"signal", "symbol", "date", "close", "dma21"}
    if not required.issubset(signals.columns):
        raise RuntimeError(f"daily_signals.csv missing required columns: {sorted(required - set(signals.columns))}")
    market_date = pd.to_datetime(signals["date"], errors="coerce").max()
    if pd.isna(market_date):
        raise RuntimeError("No valid market date found in daily_signals.csv.")
    market_date = market_date.date()
    state = load_state()
    pass_symbols = load_pass_symbols(ROOT / "fundamental_pass_candidates_2026-12-23.csv", market_date)

    if state.get("last_processed_date") == market_date.isoformat():
        print(f"Paper trading already processed {market_date}; skipping duplicate state update.")
        bars = download_bhavcopy(market_date)
        write_outputs(state, market_date, bars)
        return

    bars = download_bhavcopy(market_date)
    if state.get("last_processed_date"):
        prior = dt.date.fromisoformat(state["last_processed_date"])
        if market_date <= prior:
            raise RuntimeError(f"Out-of-order market date {market_date}; state already processed through {prior}.")
    mark_to_market(state, bars, market_date)
    pending_before = len(state["pending_entries"])
    state["pending_entries"] = [p for p in state["pending_entries"] if str(p["symbol"]).upper() in pass_symbols]
    cancelled = pending_before - len(state["pending_entries"])
    if cancelled:
        print(f"MCAPITAL gate cancelled {cancelled} previously queued entries that do not pass fundamentals.")
    fill_pending_entries(state, bars, market_date)
    queue_new_signals(state, signals, market_date, pass_symbols)
    state["last_processed_date"] = market_date.isoformat()
    save_state(state)
    write_outputs(state, market_date, bars)
    print(
        f"Paper engine complete for {market_date}: {len(state['open_positions'])} open, "
        f"{len(state['pending_entries'])} pending, cash ₹{state['cash']:.2f}. SIMULATION ONLY."
    )


if __name__ == "__main__":
    main()
