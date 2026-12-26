"""Historical, portfolio-level paper backtester for the independent swing breakout strategy.

Input layout:
  data/ohlcv/SYMBOL.csv      columns: date,open,high,low,close,volume
  data/benchmark/NIFTY500.csv columns: date,close,open,high,low,volume (OHLCV extras are fine)
Optional fundamentals CSV columns:
  symbol,report_date,sales_growth_yoy,profit_growth_yoy,roe,roce,debt_equity,operating_cash_flow_positive

All signals use data available at the signal close. Entries occur no earlier than the next session open.
This is a research simulator, not investment advice or a broker/order integration.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

try:
    from . import breakout_strategy as strategy
except ImportError:  # direct script / unittest discovery
    import breakout_strategy as strategy


def _load_ohlcv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    required = {"date", "open", "high", "low", "close", "volume"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"{path}: missing columns {sorted(missing)}")
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    for col in required - {"date"}:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=list(required)).sort_values("date").drop_duplicates("date")
    if (df[["open", "high", "low", "close"]] <= 0).any().any() or (df["volume"] < 0).any():
        raise ValueError(f"{path}: prices must be positive and volume non-negative")
    return df.reset_index(drop=True)


def _latest_fundamentals(fundamentals: pd.DataFrame | None, symbol: str, asof) -> dict | None:
    if fundamentals is None:
        return None
    rows = fundamentals[
        (fundamentals["symbol"].astype(str).str.upper() == symbol.upper())
        & (fundamentals["report_date"] <= pd.Timestamp(asof))
    ].sort_values("report_date")
    if rows.empty:
        return None
    row = rows.iloc[-1]
    result = {}
    for key in ("sales_growth_yoy", "profit_growth_yoy", "roe", "roce", "debt_equity"):
        if pd.notna(row.get(key)):
            result[key] = float(row[key])
    value = row.get("operating_cash_flow_positive", False)
    result["operating_cash_flow_positive"] = str(value).strip().lower() in ("true", "1", "yes", "y")
    return result


def _close_position(position: dict, date, price: float, reason: str, cash: float) -> tuple[float, dict]:
    gross = position["qty"] * price
    exit_fee = gross * strategy.ESTIMATED_COST_RATE
    cash += gross - exit_fee
    entry_fee = position["entry_value"] * strategy.ESTIMATED_COST_RATE
    pnl = gross - exit_fee - position["entry_value"] - entry_fee
    trade = {
        "symbol": position["symbol"],
        "entry_date": position["entry_date"].date().isoformat(),
        "exit_date": pd.Timestamp(date).date().isoformat(),
        "entry_price": round(position["entry"], 2),
        "exit_price": round(price, 2),
        "quantity": int(position["qty"]),
        "pnl": round(pnl, 2),
        "return_pct": round((pnl / (position["entry_value"] + entry_fee)) * 100, 2),
        "holding_sessions": int(position["age"]),
        "exit_reason": reason,
        "score": int(position["score"]),
    }
    return cash, trade


def _last_bar_on_or_before(frame: pd.DataFrame, end_date) -> pd.Series | None:
    """Return the last available symbol bar on/before the benchmark end date."""
    eligible = frame.loc[frame.index <= pd.Timestamp(end_date)]
    if eligible.empty:
        return None
    return eligible.iloc[-1]


def calculate_metrics(trades: list[dict], equity_curve: list[dict], initial_capital: float) -> dict:
    pnls = [float(t["pnl"]) for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    gross_profit, gross_loss = sum(wins), abs(sum(losses))
    peak = float(initial_capital)
    max_drawdown = 0.0
    for point in equity_curve:
        equity = float(point["equity"])
        peak = max(peak, equity)
        if peak:
            max_drawdown = max(max_drawdown, (peak - equity) / peak)
    return {
        "initial_capital": round(initial_capital, 2),
        "final_equity": round(float(equity_curve[-1]["equity"]) if equity_curve else initial_capital, 2),
        "net_profit": round((float(equity_curve[-1]["equity"]) if equity_curve else initial_capital) - initial_capital, 2),
        "total_trades": len(trades),
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate_pct": round(100 * len(wins) / len(trades), 2) if trades else 0.0,
        "profit_factor": round(gross_profit / gross_loss, 3) if gross_loss else (None if not gross_profit else "infinite"),
        "max_drawdown_pct": round(max_drawdown * 100, 2),
        "average_trade_pnl": round(sum(pnls) / len(pnls), 2) if pnls else 0.0,
        "estimated_cost_rate_per_side": strategy.ESTIMATED_COST_RATE,
        "data_warning": "Results depend on input data quality and do not correct survivorship bias unless historical constituents are supplied.",
    }


def run_backtest(data_dir: str | Path, benchmark_csv: str | Path,
                 fundamentals_csv: str | Path | None = None,
                 initial_capital: float = strategy.CAPITAL,
                 output_dir: str | Path | None = None,
                 start_date: str | None = None, end_date: str | None = None) -> dict:
    root = Path(data_dir)
    files = sorted((root / "ohlcv").glob("*.csv"))
    if not files:
        raise ValueError(f"No symbol CSV files found in {root / 'ohlcv'}")
    benchmark = _load_ohlcv(Path(benchmark_csv))
    if end_date:
        benchmark = benchmark[benchmark["date"] <= pd.Timestamp(end_date)].reset_index(drop=True)
    if benchmark.empty:
        raise ValueError("No benchmark rows in requested backtest window.")
    fundamentals = None
    if fundamentals_csv:
        fundamentals = pd.read_csv(fundamentals_csv)
        if not {"symbol", "report_date"}.issubset(fundamentals.columns):
            raise ValueError("Fundamentals CSV requires symbol and report_date columns.")
        fundamentals["report_date"] = pd.to_datetime(fundamentals["report_date"]).dt.normalize()

    stocks = {p.stem.upper(): strategy.add_indicators(_load_ohlcv(p)).set_index("date", drop=False) for p in files}
    # Precompute benchmark moving averages/returns once, rather than once per stock/date.
    benchmark = benchmark.copy()
    benchmark["sma50"] = benchmark["close"].rolling(50).mean()
    benchmark["sma200"] = benchmark["close"].rolling(200).mean()
    benchmark["return20"] = benchmark["close"] / benchmark["close"].shift(20) - 1
    benchmark_by_date = benchmark.set_index("date")
    # Cache date-to-row positions once; repeated pandas Index membership/get_indexer
    # calls inside the date × symbol loop were the dominant experiment cost.
    stock_date_positions = {symbol: {d: i for i, d in enumerate(frame.index)} for symbol, frame in stocks.items()}
    dates = [d for d in benchmark["date"].tolist() if start_date is None or d >= pd.Timestamp(start_date)]
    cash = float(initial_capital)
    positions: dict[str, dict] = {}
    pending: list[dict] = []
    trades: list[dict] = []
    equity_curve: list[dict] = []

    for day_index, date in enumerate(dates):
        # 1) Manage positions already held before today's open.
        for symbol in list(positions):
            pos = positions[symbol]
            frame = stocks[symbol]
            row_pos = stock_date_positions[symbol].get(date)
            if row_pos is None:
                continue
            bar = frame.iloc[row_pos]
            pos["age"] += 1
            stop_hit = float(bar["low"]) <= pos["stop"]
            target_hit = float(bar["high"]) >= pos["target"] and pos["age"] >= strategy.MIN_HOLDING_SESSIONS
            if stop_hit:
                fill = min(float(bar["open"]), pos["stop"])  # conservative gap-through stop
                cash, trade = _close_position(pos, date, fill, "stop_loss", cash)
                trades.append(trade)
                del positions[symbol]
            elif target_hit:
                cash, trade = _close_position(pos, date, pos["target"], "2R_target", cash)
                trades.append(trade)
                del positions[symbol]
            elif pos["age"] >= strategy.MAX_HOLDING_SESSIONS:
                cash, trade = _close_position(pos, date, float(bar["close"]), "20_session_time_exit", cash)
                trades.append(trade)
                del positions[symbol]

        # 2) Execute signals generated at the previous close, at today's open.
        for candidate in sorted(pending, key=lambda x: (-x["score"], x["symbol"])):
            symbol = candidate["symbol"]
            if symbol in positions or len(positions) >= strategy.MAX_OPEN_POSITIONS:
                continue
            frame = stocks[symbol]
            row_pos = stock_date_positions[symbol].get(date)
            if row_pos is None:
                continue
            entry = float(frame.iloc[row_pos]["open"])
            accepted, _ = strategy.validate_next_session_entry(candidate["signal_close"], entry, candidate["stop"])
            if not accepted:
                continue
            qty = strategy.calculate_position_size(entry, candidate["stop"], cash=cash, capital=initial_capital)
            if qty <= 0:
                continue
            value = qty * entry
            fee = value * strategy.ESTIMATED_COST_RATE
            cash -= value + fee
            risk_per_share = entry - candidate["stop"]
            positions[symbol] = {
                "symbol": symbol, "entry_date": date, "entry": entry, "stop": candidate["stop"],
                "target": entry + strategy.TARGET_R_MULTIPLE * risk_per_share, "qty": qty, "entry_value": value,
                "age": 0, "score": candidate["score"],
            }
        pending = []

        # 3) Generate signals only from bars completed today; entries are next session.
        bench_row = benchmark_by_date.loc[date]
        if pd.isna(bench_row["sma200"]) or pd.isna(bench_row["return20"]):
            continue
        benchmark_metrics = (float(bench_row["close"]), float(bench_row["sma50"]), float(bench_row["sma200"]), float(bench_row["return20"]))
        for symbol, frame in stocks.items():
            if symbol in positions:
                continue
            row_index = stock_date_positions[symbol].get(date)
            if row_index is None:
            if row_index < 200:
                continue
            try:
                result = strategy.evaluate_precomputed(
                    frame.iloc[row_index], float(frame.iloc[row_index - 20]["close"]), benchmark_metrics,
                    _latest_fundamentals(fundamentals, symbol, date),
                )
            except (ValueError, ZeroDivisionError):
                continue
            if result["signal"] == "BUY_CANDIDATE":
                pending.append({
                    "symbol": symbol, "score": result["score"],
                    "signal_close": result["close"], "stop": result["stop_price"],
                })

        # Mark portfolio to market using today's close.
        market_value = 0.0
        for symbol, pos in positions.items():
            frame = stocks[symbol]
            row_pos = stock_date_positions[symbol].get(date)
            if row_pos is not None:
                market_value += pos["qty"] * float(frame.iloc[row_pos]["close"])
            else:
                market_value += pos["qty"] * pos["entry"]
        equity_curve.append({
            "date": pd.Timestamp(date).date().isoformat(),
            "cash": round(cash, 2),
            "open_positions": len(positions),
            "equity": round(cash + market_value, 2),
        })

    # Close at the last symbol bar on or before the benchmark end date.
    # Never use a stock bar dated after the benchmark's final session.
    benchmark_end = dates[-1]
    for symbol, pos in list(positions.items()):
        frame = stocks[symbol]
        last_bar = _last_bar_on_or_before(frame, benchmark_end)
        if last_bar is None:
            # No valid post-entry quote exists inside the test window; retain
            # entry value rather than importing a future price into the test.
            exit_date = pos["entry_date"]
            last_close = float(pos["entry"])
        else:
            exit_date = last_bar["date"]
            last_close = float(last_bar["close"])
        cash, trade = _close_position(pos, exit_date, last_close, "end_of_data", cash)
        trades.append(trade)
        del positions[symbol]
    if equity_curve:
        equity_curve[-1]["cash"] = round(cash, 2)
        equity_curve[-1]["open_positions"] = 0
        equity_curve[-1]["equity"] = round(cash, 2)

    summary = calculate_metrics(trades, equity_curve, initial_capital)
    result = {"summary": summary, "trades": trades, "equity_curve": equity_curve}
    if output_dir:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(trades).to_csv(out / "trades.csv", index=False)
        pd.DataFrame(equity_curve).to_csv(out / "equity_curve.csv", index=False)
        (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description="Run the NSE swing-breakout historical paper backtest.")
    parser.add_argument("--data-dir", default="data", help="Folder containing ohlcv/SYMBOL.csv")
    parser.add_argument("--benchmark", default="data/benchmark/NIFTY500.csv")
    parser.add_argument("--fundamentals", default=None, help="Optional point-in-time fundamentals CSV")
    parser.add_argument("--output-dir", default="backtest_results")
    args = parser.parse_args()
    result = run_backtest(args.data_dir, args.benchmark, args.fundamentals, output_dir=args.output_dir)
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
