"""Download NSE daily cash-market OHLCV and Nifty 500 index history.

This intentionally uses the *current* Nifty 500 constituent list for the first
data build. It does not recreate historical index membership; backtest results
must therefore be labelled as survivorship-biased until point-in-time
constituents are added.
"""
from __future__ import annotations

import argparse
import io
import time
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

BASE = "https://nsearchives.nseindia.com"
CONSTITUENTS_URL = "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept": "*/*",
    "Referer": "https://www.nseindia.com/",
}
OHLCV_COLUMNS = ["date", "open", "high", "low", "close", "volume"]


def _get(session: requests.Session, url: str, attempts: int = 4) -> bytes | None:
    for attempt in range(attempts):
        try:
            response = session.get(url, headers=HEADERS, timeout=35)
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return response.content
        except requests.RequestException:
            if attempt == attempts - 1:
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def _read_csv_bytes(payload: bytes) -> pd.DataFrame:
    if payload[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
            if not names:
                raise ValueError("ZIP archive contains no CSV file")
            with archive.open(names[0]) as handle:
                return pd.read_csv(handle)
    return pd.read_csv(io.BytesIO(payload))


def parse_bhavcopy(payload: bytes, session_date: str, symbols: set[str]) -> pd.DataFrame:
    raw = _read_csv_bytes(payload)
    raw.columns = [str(c).strip().lower() for c in raw.columns]
    aliases = {
        "symbol": ("tckrsymb", "symbol"),
        "series": ("sctysrs", "series"),
        "open": ("opnpric", "open"),
        "high": ("hghpric", "high"),
        "low": ("lwpric", "low"),
        "close": ("clspric", "close"),
        "volume": ("ttltradgvol", "tottrdqty", "totaltradedquantity"),
    }
    selected = {}
    for target, choices in aliases.items():
        found = next((name for name in choices if name in raw.columns), None)
        if found is None:
            raise ValueError(f"Bhavcopy missing {target}; columns={list(raw.columns)}")
        selected[target] = found
    df = pd.DataFrame({
        target: raw[source] for target, source in selected.items()
    })
    df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
    df["series"] = df["series"].astype(str).str.strip().str.upper()
    df = df[(df["series"] == "EQ") & df["symbol"].isin(symbols)].copy()
    df["date"] = session_date
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["open", "high", "low", "close", "volume"])
    df = df[(df[["open", "high", "low", "close"]] > 0).all(axis=1) & (df["volume"] >= 0)]
    return df[["symbol"] + OHLCV_COLUMNS]


def parse_index_file(payload: bytes, session_date: str) -> dict | None:
    raw = _read_csv_bytes(payload)
    raw.columns = [str(c).strip().lower() for c in raw.columns]
    name_col = next((c for c in ("index name", "indexname") if c in raw.columns), None)
    close_col = next((c for c in ("closing index value", "closingindexvalue") if c in raw.columns), None)
    if not name_col or not close_col:
        raise ValueError(f"Index file schema not recognised: {list(raw.columns)}")
    row = raw[raw[name_col].astype(str).str.strip().str.upper().isin(("NIFTY 500", "NIFTY500"))]
    if row.empty:
        return None
    row = row.iloc[0]
    def number(*names):
        col = next((n for n in names if n in raw.columns), None)
        return pd.to_numeric(row[col], errors="coerce") if col else float("nan")
    close = number("closing index value", "closingindexvalue")
    if pd.isna(close):
        return None
    return {
        "date": session_date,
        "open": number("open index value", "openindexvalue"),
        "high": number("high index value", "highindexvalue"),
        "low": number("low index value", "lowindexvalue"),
        "close": close,
        "volume": 0,
    }


def bhavcopy_url(day: date) -> str:
    if day >= date(2024, 7, 8):
        return f"{BASE}/content/cm/BhavCopy_NSE_CM_0_0_0_{day:%Y%m%d}_F_0000.csv.zip"
    return f"{BASE}/content/historical/EQUITIES/{day:%Y}/{day:%b}".upper().replace(
        "HTTPS://NSearchives.NSEindia.com", BASE
    ) + f"/cm{day:%d%b%Y}bhav.csv.zip".upper()


def index_url(day: date) -> str:
    return f"{BASE}/content/indices/ind_close_all_{day:%d%m%Y}.csv"


def load_universe(session: requests.Session) -> tuple[set[str], pd.DataFrame]:
    payload = _get(session, CONSTITUENTS_URL)
    if not payload:
        raise RuntimeError("Could not download official Nifty 500 constituent CSV.")
    frame = pd.read_csv(io.BytesIO(payload))
    frame.columns = [str(c).strip().lower() for c in frame.columns]
    symbol_col = next((c for c in ("symbol", "ticker") if c in frame.columns), None)
    if not symbol_col:
        raise ValueError(f"Constituent CSV has no Symbol column: {list(frame.columns)}")
    symbols = set(frame[symbol_col].dropna().astype(str).str.strip().str.upper())
    if len(symbols) < 450:
        raise ValueError(f"Unexpectedly small constituent list: {len(symbols)}")
    return symbols, frame


def download(start: date, end: date, output: Path) -> dict:
    if end < start:
        raise ValueError("End date must be on or after start date.")
    session = requests.Session()
    symbols, universe = load_universe(session)
    (output / "ohlcv").mkdir(parents=True, exist_ok=True)
    (output / "benchmark").mkdir(parents=True, exist_ok=True)
    universe.to_csv(output / "universe_current.csv", index=False)

    stock_rows = 0
    index_rows = []
    downloaded = 0
    missing = 0
    day = start
    while day <= end:
        if day.weekday() < 5:
            session_date = day.isoformat()
            bhav = _get(session, bhavcopy_url(day))
            idx = _get(session, index_url(day))
            if bhav and idx:
                try:
                    rows = parse_bhavcopy(bhav, session_date, symbols)
                    index_row = parse_index_file(idx, session_date)
                    if index_row and not rows.empty:
                        for symbol, group in rows.groupby("symbol"):
                            path = output / "ohlcv" / f"{symbol}.csv"
                            group[OHLCV_COLUMNS].to_csv(path, mode="a", header=not path.exists(), index=False)
                        index_rows.append(index_row)
                        stock_rows += len(rows)
                        downloaded += 1
                    else:
                        missing += 1
                except Exception as exc:
                    print(f"SKIP {session_date}: {exc}", flush=True)
                    missing += 1
            else:
                missing += 1
            if day.day in (1, 15):
                print(f"Progress {session_date}: days={downloaded}, missing={missing}, stock_rows={stock_rows}", flush=True)
            time.sleep(0.15)
        day += timedelta(days=1)

    if index_rows:
        benchmark = pd.DataFrame(index_rows).drop_duplicates("date").sort_values("date")
        benchmark.to_csv(output / "benchmark" / "NIFTY500.csv", index=False)
    for path in (output / "ohlcv").glob("*.csv"):
        frame = pd.read_csv(path).drop_duplicates("date").sort_values("date")
        frame.to_csv(path, index=False)
    summary = {
        "requested_start": start.isoformat(), "requested_end": end.isoformat(),
        "current_constituents_count": len(symbols), "trading_days_downloaded": downloaded,
        "trading_days_missing_or_unparsed": missing, "stock_rows": stock_rows,
        "symbols_with_data": len(list((output / "ohlcv").glob("*.csv"))),
        "benchmark_rows": len(index_rows),
        "survivorship_warning": "Uses the current constituent list for the full requested period; not point-in-time historical membership.",
        "corporate_action_warning": "Raw bhavcopy prices are not split/bonus adjusted. Adjustments are required before reliable long-horizon backtesting.",
    }
    (output / "download_summary.json").write_text(pd.Series(summary).to_json(indent=2), encoding="utf-8")
    print(pd.Series(summary).to_json(indent=2), flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="YYYY-MM-DD")
    parser.add_argument("--output", default="data")
    args = parser.parse_args()
    download(date.fromisoformat(args.start), date.fromisoformat(args.end), Path(args.output))


if __name__ == "__main__":
    main()
