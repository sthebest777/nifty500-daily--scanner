"""Historical 5-minute backtest for the EMA5 short-only intraday strategy.

Yahoo Finance free intraday history is limited (typically about 60 days for 5m bars).
This is a simulation only; it does not connect to a broker or place orders.
"""
from __future__ import annotations

import datetime as dt
import time
from pathlib import Path

import pandas as pd
import yfinance as yf

import ema5_engine as engine

BATCH_SIZE = 25
HISTORY_PERIOD = "60d"
INTERVAL = "5m"
OUTPUT = Path("backtest_outputs")


def download_history(symbols):
    """Download historical candles in small batches to reduce Yahoo throttling."""
    frames = {}
    failures = []
    for start in range(0, len(symbols), BATCH_SIZE):
        batch = symbols[start:start + BATCH_SIZE]
        try:
            raw = yf.download(
                tickers=batch,
                period=HISTORY_PERIOD,
                interval=INTERVAL,
                group_by="ticker",
                auto_adjust=False,
                prepost=False,
                threads=True,
                progress=False,
                timeout=35,
            )
            for ticker in batch:
                frame = engine.normalise(raw, ticker)
                if frame.empty:
                    failures.append(ticker)
                    continue
                frame = frame.copy()
                frame["ema5"] = frame["close"].ewm(
                    span=5, adjust=False, min_periods=5
                ).mean()
                # Keep only regular NSE session bars.
                frame = frame[
                    (frame.index.time >= dt.time(9, 15))
                    & (frame.index.time <= dt.time(15, 25))
                ]
                if not frame.empty:
                    frames[ticker] = frame
                else:
                    failures.append(ticker)
        except Exception as exc:
            failures.extend(batch)
            print(f"Yahoo batch {start // BATCH_SIZE + 1} warning: {exc}")
        print(f"Downloaded batches: {min(start + len(batch), len(symbols))}/{len(symbols)}")
        time.sleep(1)
    return frames, failures


def calculate_metrics(trades):
    if not trades:
        return {
            "closed_trades": 0, "wins": 0, "losses": 0, "win_rate_pct": 0.0,
            "net_pnl": 0.0, "gross_pnl": 0.0, "costs": 0.0,
            "profit_factor": 0.0, "average_net_trade": 0.0,
        }
    pnl = [float(t["net_pnl"]) for t in trades]
    wins = [x for x in pnl if x > 0]
    losses = [x for x in pnl if x < 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    return {
        "closed_trades": len(pnl),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": round(100 * len(wins) / len(pnl), 2),
        "net_pnl": round(sum(pnl), 2),
        "gross_pnl": round(sum(float(t["gross_pnl"]) for t in trades), 2),
        "costs": round(sum(float(t["estimated_costs"]) for t in trades), 2),
        "profit_factor": round(gross_profit / gross_loss, 3) if gross_loss else (float("inf") if gross_profit else 0.0),
        "average_net_trade": round(sum(pnl) / len(pnl), 2),
    }


def run_backtest(frames):
    state = engine.empty_state()
    events = []
    # Build one chronological event stream so the five-position cap is portfolio-wide.
    timeline = {}
    for symbol, frame in frames.items():
        for ts, row in frame.iterrows():
            if pd.isna(row["ema5"]):
                continue
            timeline.setdefault(ts, []).append((symbol, row))

    current_day = None
    last_close_by_symbol = {}
    for ts in sorted(timeline):
        day = ts.date()
        if current_day is not None and day != current_day:
            # Alerts cannot carry over to the next trading session.
            state["alerts"].clear()
        current_day = day
        for symbol, row in sorted(timeline[ts], key=lambda item: item[0]):
            event = engine.process_bar(state, symbol, row, ts)
            if event:
                events.append(event)
            last_close_by_symbol[symbol] = (ts, float(row["close"]))

        # At the last available candle of a session, flatten any residual positions.
        next_day_exists = any(t.date() > day for t in timeline if t > ts)
        if not next_day_exists:
            # This is the final data timestamp; final residual positions are closed below.
            pass

    # Defensive close for symbols whose feed did not provide a 15:20 candle.
    for pos in list(state["open_positions"]):
        last = last_close_by_symbol.get(pos["symbol"])
        if last:
            ts, price = last
            trade = engine.close_position(state, pos, price, ts.isoformat(), "END_OF_DATA")
            state["open_positions"].remove(pos)
            events.append({
                "time": ts.isoformat(), "symbol": pos["symbol"],
                "event": "END_OF_DATA", "price": trade["exit_price"],
                "detail": f"Closed at final available candle; net P&L ₹{trade['net_pnl']:.2f}",
            })
    return state, events


def main():
    OUTPUT.mkdir(exist_ok=True)
    symbols = engine.get_symbols()
    print(f"NSE Nifty 500 symbols listed: {len(symbols)}")
    frames, failures = download_history(symbols)
    if not frames:
        raise RuntimeError("No usable Yahoo Finance 5-minute history downloaded.")
    print(f"Symbols with history: {len(frames)}; unavailable/failed: {len(failures)}")

    state, events = run_backtest(frames)
    metrics = calculate_metrics(state["trades"])
    trades = pd.DataFrame(state["trades"])
    signals = pd.DataFrame(events, columns=["time", "symbol", "event", "price", "detail"])
    trades.to_csv(OUTPUT / "ema5_backtest_trades.csv", index=False)
    signals.to_csv(OUTPUT / "ema5_backtest_events.csv", index=False)
    pd.DataFrame([metrics]).to_csv(OUTPUT / "ema5_backtest_summary.csv", index=False)
    pd.DataFrame({"symbol": failures}).to_csv(OUTPUT / "ema5_symbols_without_data.csv", index=False)

    start = min(frame.index.min() for frame in frames.values()).date()
    end = max(frame.index.max() for frame in frames.values()).date()
    report = [
        "# EMA 5 Strategy — Historical Back-test",
        "",
        "**SIMULATION ONLY — no broker connection or live orders.**",
        "",
        f"- Data source: Yahoo Finance free 5-minute candles; requested period: {HISTORY_PERIOD}.",
        f"- Actual candle coverage: {start} to {end}.",
        f"- Nifty 500 symbols with usable data: {len(frames)} / {len(symbols)}.",
        f"- Symbols unavailable or failed: {len(failures)}.",
        f"- Starting virtual capital: ₹{engine.INITIAL_CAPITAL:,.2f}.",
        f"- Risk budget: {engine.RISK_FRACTION:.0%} of initial capital per trade.",
        f"- Maximum simultaneous positions: {engine.MAX_POSITIONS}.",
        f"- Maximum allocation per stock: {engine.MAX_ALLOCATION:.0%}.",
        f"- Target: {engine.REWARD_RISK:.1f}R; estimated costs: {engine.COST_RATE:.2%} each side.",
        "",
        "## Results",
        "",
        f"- Closed trades: {metrics['closed_trades']}",
        f"- Winning trades: {metrics['wins']}; losing trades: {metrics['losses']}",
        f"- Win rate: {metrics['win_rate_pct']:.2f}%",
        f"- Gross P&L: ₹{metrics['gross_pnl']:,.2f}",
        f"- Estimated costs: ₹{metrics['costs']:,.2f}",
        f"- Net P&L: ₹{metrics['net_pnl']:,.2f}",
        f"- Profit factor: {metrics['profit_factor']}",
        f"- Average net P&L per trade: ₹{metrics['average_net_trade']:,.2f}",
        "",
        "## Important limitations",
        "",
        "- Yahoo Finance is an unofficial free data source; intraday history may be delayed, incomplete, adjusted, or rate-limited.",
        "- Free 5-minute history is limited, so this is not a multi-year test.",
        "- If a stop and target are both touched in one candle, the stop is assumed first.",
        "- The model uses candle OHLC prices and estimated costs; actual fills, slippage, liquidity, taxes, and broker charges may differ.",
        "- Results are historical simulation, not a prediction or evidence of future profitability.",
        "",
        "See the CSV files in this workflow artifact for trade-by-trade details.",
    ]
    (OUTPUT / "ema5_backtest_report.md").write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report))


if __name__ == "__main__":
    main()
