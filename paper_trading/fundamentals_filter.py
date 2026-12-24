"""Fail-closed MCAPITAL fundamental allow-list for forward paper trading only."""
from __future__ import annotations

from pathlib import Path
import pandas as pd


def load_pass_symbols(csv_path: str | Path, signal_date, max_age_days: int = 120) -> set[str]:
    """Return PASS symbols only when the snapshot is not from the future or stale."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"MCAPITAL fundamentals file missing: {path}")
    frame = pd.read_csv(path)
    required = {"NSE symbol", "fundamental_screen_status", "data_as_of"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"MCAPITAL fundamentals file missing columns: {sorted(missing)}")
    dates = pd.to_datetime(frame["data_as_of"], errors="coerce").dropna()
    if dates.empty:
        raise ValueError("MCAPITAL fundamentals file has no valid data_as_of date.")
    snapshot_date = dates.max().normalize()
    asof = pd.Timestamp(signal_date).normalize()
    age = (asof - snapshot_date).days
    if age < 0:
        raise ValueError("MCAPITAL fundamentals snapshot is newer than the signal date; refusing look-ahead.")
    if age > max_age_days:
        raise ValueError(f"MCAPITAL fundamentals snapshot is stale ({age} days; maximum {max_age_days}).")
    pass_rows = frame[
        frame["fundamental_screen_status"].astype(str).str.strip().str.upper().eq("PASS")
    ]
    symbols = pass_rows["NSE symbol"].dropna().astype(str).str.strip().str.upper()
    return {symbol for symbol in symbols if symbol}


def apply_fundamental_gate(signals: pd.DataFrame, pass_symbols: set[str]) -> tuple[pd.DataFrame, int, int]:
    """Keep all non-BUY rows; retain BUY rows only for fundamental PASS symbols."""
    result = signals.copy()
    is_buy = result["signal"].astype(str).str.upper().eq("BUY")
    buy_count = int(is_buy.sum())
    allowed = result["symbol"].astype(str).str.strip().str.upper().isin(pass_symbols)
    result = result.loc[~is_buy | allowed].copy()
    return result, buy_count, int((is_buy & allowed).sum())


def filter_pending_entries(pending: list[dict], pass_symbols: set[str]) -> tuple[list[dict], int]:
    """Cancel queued entries that fail the fundamental allow-list before execution."""
    kept = [item for item in pending if str(item.get("symbol", "")).strip().upper() in pass_symbols]
    return kept, len(pending) - len(kept)
