"""Daily Nifty 500 stock-selection pipeline. Paper trading only."""
import datetime as dt
import io
import time
import zipfile
from zoneinfo import ZoneInfo
from pathlib import Path

import pandas as pd
import requests

from scanner import get_constituents, BHAVCOPY_BASES, HEADERS
from stock_selection.stock_ranking import rank_stock
from stock_selection.trade_levels import calculate_trade_levels

FUNDAMENTALS_FILE = Path("data/fundamentals.csv")
OUTPUT_FILE = Path("stock_selection_report.csv")
REPORT_FILE = Path("stock_selection_report.md")
SESSION = requests.Session()
SESSION.headers.update(HEADERS)


def download_ohlcv(day):
    """Download one official NSE CM UDiFF bhavcopy and retain EQ OHLCV."""
    filename = f"BhavCopy_NSE_CM_0_0_0_{day:%Y%m%d}_F_0000.csv.zip"
    for base in BHAVCOPY_BASES:
        try:
            response = SESSION.get(base + filename, timeout=35)
            if response.status_code == 404:
                continue
            response.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                csv_name = next(n for n in archive.namelist() if n.lower().endswith(".csv"))
                frame = pd.read_csv(archive.open(csv_name))
            required = {"TckrSymb", "SctySrs", "OpnPric", "HghPric", "LwPric", "ClsPric", "TtlTradgVol"}
            if not required.issubset(frame.columns):
                raise RuntimeError(f"Unexpected NSE columns: {sorted(frame.columns)}")
            frame = frame[frame["SctySrs"].astype(str).str.strip().eq("EQ")].copy()
            frame["symbol"] = frame["TckrSymb"].astype(str).str.strip()
            for source, target in [("OpnPric", "open"), ("HghPric", "high"), ("LwPric", "low"),
                                   ("ClsPric", "close"), ("TtlTradgVol", "volume")]:
                frame[target] = pd.to_numeric(frame[source], errors="coerce")
            frame["date"] = pd.Timestamp(day)
            # Traded value is calculated from close x volume as a conservative proxy.
            frame["turnover"] = frame["close"] * frame["volume"]
            return frame[["date", "symbol", "open", "high", "low", "close", "volume", "turnover"]].dropna()
        except Exception as exc:
            print(f"Bhavcopy attempt failed for {day}: {exc}")
    return None


def collect_ohlcv(calendar_days=100):
    frames = []
    india_today = dt.datetime.now(ZoneInfo("Asia/Kolkata")).date()
    for offset in range(1, calendar_days + 1):
        day = india_today - dt.timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        frame = download_ohlcv(day)
        if frame is not None and not frame.empty:
            frames.append(frame)
        time.sleep(0.15)
    if not frames:
        raise RuntimeError("No NSE OHLCV bhavcopies downloaded; refusing to create a stock-selection report.")
    history = pd.concat(frames, ignore_index=True)
    return history.drop_duplicates(["date", "symbol"]).sort_values(["symbol", "date"])


def fetch_nifty50_return():
    """Fetch Nifty 50 benchmark close series from Yahoo Finance's free chart endpoint."""
    url = "https://query1.finance.yahoo.com/v8/finance/chart/%5ENSEI?range=3mo&interval=1d"
    response = requests.get(url, headers={"User-Agent": HEADERS["User-Agent"]}, timeout=30)
    response.raise_for_status()
    result = response.json()["chart"]["result"][0]
    closes = [x for x in result["indicators"]["quote"][0]["close"] if x is not None]
    if len(closes) < 21:
        raise RuntimeError("Nifty 50 benchmark has fewer than 21 daily closes.")
    return (float(closes[-1]) / float(closes[-21]) - 1.0) * 100.0


def rsi_value(close, period=14):
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    if pd.isna(gain.iloc[-1]) or pd.isna(loss.iloc[-1]):
        return None
    if loss.iloc[-1] == 0:
        return 100.0
    return float(100 - (100 / (1 + gain.iloc[-1] / loss.iloc[-1])))


def make_technical_row(group, benchmark_return):
    group = group.sort_values("date").drop_duplicates("date").tail(60).copy()
    if len(group) < 22:
        return None
    group["sma10"] = group["close"].rolling(10).mean()
    group["sma21"] = group["close"].rolling(21).mean()
    group["avgvol20"] = group["volume"].shift(1).rolling(20).mean()
    group["avgturnover20"] = group["turnover"].shift(1).rolling(20).mean()
    previous_high = group["high"].shift(1).rolling(20).max()
    latest = group.iloc[-1]
    prior_close = group["close"].shift(1)
    true_range = pd.concat([
        group["high"] - group["low"],
        (group["high"] - prior_close).abs(),
        (group["low"] - prior_close).abs(),
    ], axis=1).max(axis=1)
    atr = true_range.rolling(14).mean().iloc[-1]
    if pd.isna(latest["sma10"]) or pd.isna(latest["sma21"]) or pd.isna(latest["avgvol20"]) or pd.isna(atr):
        return None
    stock_return = (float(latest["close"]) / float(group.iloc[-21]["close"]) - 1) * 100
    volume_ratio = float(latest["volume"] / latest["avgvol20"]) if latest["avgvol20"] else None
    return {
        "close": float(latest["close"]),
        "sma10": float(latest["sma10"]),
        "sma21": float(latest["sma21"]),
        "relative_strength_pct": stock_return - benchmark_return,
        "breakout_20d": "yes" if latest["close"] > previous_high.iloc[-1] else "no",
        "volume_ratio": volume_ratio,
        "rsi": rsi_value(group["close"]),
        "atr_pct": float(atr / latest["close"] * 100) if latest["close"] else None,
        "avg_daily_turnover": float(latest["avgturnover20"]) if pd.notna(latest["avgturnover20"]) else None,
        "abnormal_gap": "yes" if abs((latest["open"] / group.iloc[-2]["close"] - 1) * 100) >= 5 else "no",
        "date": latest["date"].date().isoformat(),
    }


def load_fundamentals():
    if not FUNDAMENTALS_FILE.exists():
        raise RuntimeError("data/fundamentals.csv is missing.")
    frame = pd.read_csv(FUNDAMENTALS_FILE, dtype=str).fillna("")
    if "symbol" not in frame.columns:
        raise RuntimeError("Fundamentals CSV must contain a symbol column.")
    frame["symbol"] = frame["symbol"].astype(str).str.strip()
    return {row["symbol"]: row.to_dict() for _, row in frame.iterrows() if row["symbol"]}


def run_engine():
    print("Loading official Nifty 500 constituents and NSE daily OHLCV...")
    constituents = get_constituents()
    history = collect_ohlcv()
    latest_date = history["date"].max().date()
    india_today = dt.datetime.now(ZoneInfo("Asia/Kolkata")).date()
    if (india_today - latest_date).days > 5:
        raise RuntimeError(f"Latest NSE data is stale: {latest_date}. No report will be issued.")
    benchmark_return = fetch_nifty50_return()
    fundamentals = load_fundamentals()
    records = []
    for _, item in constituents.iterrows():
        symbol = item["symbol"]
        group = history[history["symbol"].eq(symbol)].sort_values("date")
        technical = make_technical_row(group, benchmark_return)
        base = fundamentals.get(symbol, {})
        row = dict(base)
        row.update(technical or {})
        row["symbol"] = symbol
        row["company_name"] = base.get("company_name") or item.get("company", "")
        result = rank_stock(row)
        result["company_name"] = row["company_name"]
        result["close"] = row.get("close")
        result["data_date"] = (technical or {}).get("date", "")
        result["entry_price"] = ""
        result["stop_loss"] = ""
        result["target"] = ""
        result["quantity"] = ""
        result["risk_amount"] = ""
        if result["data_complete"] and result["total_score"] >= 65 and row.get("atr_pct"):
            levels = calculate_trade_levels(
                row["close"], row["close"] - 2 * (row["close"] * row["atr_pct"] / 100)
            )
            if levels:
                result.update({
                    "entry_price": levels["entry_price"], "stop_loss": levels["stop_price"],
                    "target": levels["target_price"], "quantity": levels["quantity"],
                    "risk_amount": levels["risk_amount"],
                })
        records.append(result)

    output = pd.DataFrame(records).sort_values(
        ["data_complete", "total_score"], ascending=[False, False]
    )
    output.to_csv(OUTPUT_FILE, index=False)
    complete = output[output["data_complete"]]
    eligible = complete[complete["total_score"] >= 65].head(5)
    lines = [
        "# Nifty 500 Smart Stock Selection — PAPER ONLY", "",
        f"- NSE data date: **{latest_date}**",
        f"- Nifty 50 20-session return: **{benchmark_return:.2f}%**",
        f"- Constituents checked: **{len(output)}**",
        f"- Complete fundamental + technical + risk records: **{len(complete)}**",
        f"- Eligible paper-trade candidates (maximum 5): **{len(eligible)}**",
        f"- Incomplete records excluded: **{len(output) - len(complete)}**", "",
        "## Top eligible stocks", "",
    ]
    if eligible.empty:
        lines.append("No eligible stocks. Fundamental CSV is empty or required data is incomplete. No paper trades generated.")
    else:
        for _, r in eligible.head(10).iterrows():
            lines.append(
                f"- **{r['symbol']}** ({r['company_name']}) — {r['total_score']}/100 "
                f"(Fundamental {r['fundamental_score']}/35, Technical {r['technical_score']}/50, "
                f"Risk {r['risk_score']}/15); close ₹{r['close']}; paper entry ₹{r['entry_price']}, "
                f"stop ₹{r['stop_loss']}, target ₹{r['target']}, quantity {r['quantity']}, "
                f"risk ₹{r['risk_amount']}."
            )
    lines += ["", "## Data-quality and safety", "",
        "Fundamental values come only from data/fundamentals.csv maintained in this repository. Missing fields are not estimated and prevent eligibility.",
        "NSE CM UDiFF Bhavcopy supplies OHLCV. Nifty 50 benchmark return is fetched from Yahoo Finance's free chart endpoint.",
        "Position sizing uses ₹1,00,000 virtual capital, 1% risk per trade, 2:1 reward/risk and a maximum 20-session holding period. The report lists at most five paper-trade candidates; it does not maintain an open-position ledger or simulate exits across days.",
        "**PAPER ONLY: this program does not connect to a broker and cannot place live orders.**"]
    REPORT_FILE.write_text("\n".join(lines), encoding="utf-8")
    print(f"Created {REPORT_FILE} and {OUTPUT_FILE}; eligible={len(eligible)}, complete={len(complete)}.")


if __name__ == "__main__":
    run_engine()
