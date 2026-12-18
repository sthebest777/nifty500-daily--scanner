"""Download NSE CM UDiFF daily bars and run the paper-only engine."""
import io
import zipfile
import datetime as dt
from pathlib import Path

import pandas as pd
import requests

from paper_engine import run_paper_engine

CONSTITUENT_URLS = [
    "https://archives.nseindia.com/content/indices/ind_nifty500list.csv",
    "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv",
]
BHAVCOPY_BASES = [
    "https://archives.nseindia.com/content/cm/",
    "https://nsearchives.nseindia.com/content/cm/",
]
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept": "*/*",
    "Referer": "https://www.nseindia.com/",
}


def get_nifty500_symbols(session):
    last_error = None
    for url in CONSTITUENT_URLS:
        try:
            response = session.get(url, timeout=30)
            response.raise_for_status()
            frame = pd.read_csv(io.BytesIO(response.content))
            frame.columns = [str(c).strip() for c in frame.columns]
            if "Symbol" not in frame.columns:
                raise RuntimeError(f"Unexpected Nifty 500 CSV columns: {list(frame.columns)}")
            symbols = set(frame["Symbol"].astype(str).str.strip())
            if len(symbols) < 450:
                raise RuntimeError(f"Only {len(symbols)} Nifty 500 symbols were loaded.")
            return symbols
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"Could not load official Nifty 500 constituent list: {last_error}")


def download_day(session, day, symbols):
    filename = f"BhavCopy_NSE_CM_0_0_0_{day:%Y%m%d}_F_0000.csv.zip"
    last_error = None
    for base in BHAVCOPY_BASES:
        try:
            response = session.get(base + filename, timeout=30)
            if response.status_code == 404:
                continue
            response.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                csv_names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
                if not csv_names:
                    raise RuntimeError(f"No CSV found inside {filename}")
                frame = pd.read_csv(archive.open(csv_names[0]))
            frame.columns = [str(c).strip() for c in frame.columns]
            required = {"TckrSymb", "SctySrs", "OpnPric", "HghPric", "LwPric", "ClsPric"}
            if not required.issubset(frame.columns):
                raise RuntimeError(f"Unexpected NSE Bhavcopy columns: {sorted(frame.columns)}")
            frame = frame[frame["SctySrs"].astype(str).str.strip().eq("EQ")].copy()
            frame["symbol"] = frame["TckrSymb"].astype(str).str.strip()
            frame = frame[frame["symbol"].isin(symbols)].copy()
            for source, target in [("OpnPric", "open"), ("HghPric", "high"),
                                   ("LwPric", "low"), ("ClsPric", "close")]:
                frame[target] = pd.to_numeric(frame[source], errors="coerce")
            frame["date"] = day.isoformat()
            keep = ["date", "symbol", "open", "high", "low", "close"]
            if "TtlTradgVol" in frame.columns:
                frame["volume"] = pd.to_numeric(frame["TtlTradgVol"], errors="coerce")
                keep.append("volume")
            return frame[keep].dropna(subset=["open", "high", "low", "close"])
        except Exception as exc:
            last_error = exc
    if last_error:
        raise RuntimeError(f"Could not parse NSE Bhavcopy for {day}: {last_error}")
    return None


def download_history(days_back=60):
    session = requests.Session()
    session.headers.update(HEADERS)
    symbols = get_nifty500_symbols(session)
    frames = []
    successful_days = []
    today = dt.date.today()
    for offset in range(1, days_back + 1):
        day = today - dt.timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        try:
            frame = download_day(session, day, symbols)
            if frame is not None and not frame.empty:
                frames.append(frame)
                successful_days.append(day.isoformat())
        except Exception as exc:
            print(f"WARNING: {exc}")
    if not frames:
        raise RuntimeError("No usable NSE Bhavcopy history downloaded.")
    history = pd.concat(frames, ignore_index=True)
    history = history.drop_duplicates(["date", "symbol"]).sort_values(["symbol", "date"])
    if history["date"].nunique() < 22:
        raise RuntimeError(f"Only {history['date'].nunique()} NSE sessions available; at least 22 are required.")
    coverage = history[history["date"] == history["date"].max()]["symbol"].nunique()
    if coverage < 450:
        raise RuntimeError(f"Latest-session coverage is only {coverage} stocks; refusing paper simulation.")
    print(f"NSE history: {len(successful_days)} sessions; latest coverage {coverage}/500.")
    return history


def main():
    signals_path = Path("daily_signals.csv")
    if not signals_path.exists():
        raise RuntimeError("daily_signals.csv not found. Run scanner.py before the paper engine.")
    signals = pd.read_csv(signals_path)
    history = download_history()
    result = run_paper_engine(\n        signals, history,\n        state_path=Path(__file__).with_name("state.json"),\n        output_dir=Path(__file__).parent,\n    )
    print("Paper portfolio date:", result["date"])
    print("Equity: ₹{:,.2f}".format(result["equity"]))
    print("Open positions:", result["open_positions"])
    print("Pending entries:", result["pending_entries"])
    for event in result["events"]:
        print(event)


if __name__ == "__main__":
    main()
