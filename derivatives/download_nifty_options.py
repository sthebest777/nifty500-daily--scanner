"""Download NSE UDiFF NIFTY index-option bhavcopy from official daily archives."""
import argparse
import io
import time
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

BASE = "https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{date}_F_0000.csv.zip"


def dates_between(start, end):
    d = start
    while d <= end:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


def download_day(session, d):
    url = BASE.format(date=d.strftime("%Y%m%d"))
    response = session.get(url, timeout=30)
    if response.status_code in (404, 403):
        return None
    response.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(response.content)) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
        if not names:
            raise ValueError(f"No CSV in NSE archive for {d}")
        with zf.open(names[0]) as f:
            return pd.read_csv(f, low_memory=False)


def normalize(raw, d):
    required = {"TckrSymb", "FinInstrmTp", "XpryDt", "StrkPric", "OptnTp",
                "OpnPric", "HghPric", "LwPric", "ClsPric", "TtlTradgVol",
                "OpnIntrst", "NewBrdLotQty", "UndrlygPric"}
    missing = required - set(raw.columns)
    if missing:
        raise ValueError(f"UDiFF columns missing: {sorted(missing)}")
    x = raw[(raw["TckrSymb"].astype(str).str.upper() == "NIFTY") &
            (raw["FinInstrmTp"].astype(str).str.upper() == "IDO")].copy()
    if x.empty:
        return pd.DataFrame(), None
    out = pd.DataFrame({
        "date": pd.to_datetime(d),
        "expiry": pd.to_datetime(x["XpryDt"], errors="coerce", dayfirst=True),
        "strike": pd.to_numeric(x["StrkPric"], errors="coerce"),
        "option_type": x["OptnTp"].astype(str).str.upper().str.strip(),
        "open": pd.to_numeric(x["OpnPric"], errors="coerce"),
        "high": pd.to_numeric(x["HghPric"], errors="coerce"),
        "low": pd.to_numeric(x["LwPric"], errors="coerce"),
        "close": pd.to_numeric(x["ClsPric"], errors="coerce"),
        "volume": pd.to_numeric(x["TtlTradgVol"], errors="coerce"),
        "open_interest": pd.to_numeric(x["OpnIntrst"], errors="coerce"),
        "lot_size": pd.to_numeric(x["NewBrdLotQty"], errors="coerce"),
    })
    spot = pd.to_numeric(x["UndrlygPric"], errors="coerce").dropna()
    spot_close = float(spot.median()) if not spot.empty else None
    out = out.dropna()
    out = out[out["option_type"].isin(["CE", "PE"])]
    return out, spot_close


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--start", default="2024-07-08")
    p.add_argument("--end", default=date.today().isoformat())
    p.add_argument("--output", default="data/derivatives")
    p.add_argument("--delay", type=float, default=0.25)
    a = p.parse_args()
    start, end = date.fromisoformat(a.start), date.fromisoformat(a.end)
    if start < date(2024, 7, 8):
        raise ValueError("This downloader handles UDiFF only; start date must be 2024-07-08 or later.")
    outdir = Path(a.output)
    outdir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (compatible; historical research downloader)", "Accept": "*/*", "Referer": "https://www.nseindia.com/"})
    options, spot, failed = [], [], []
    dates = list(dates_between(start, end))
    for i, d in enumerate(dates, 1):
        try:
            raw = download_day(session, d)
            if raw is None:
                continue
            opt, underlying = normalize(raw, d)
            if not opt.empty and underlying is not None:
                options.append(opt)
                spot.append({"date": pd.Timestamp(d), "close": underlying})
        except Exception as exc:
            failed.append({"date": d.isoformat(), "error": str(exc)[:250]})
        if i % 25 == 0:
            print(f"Processed {i}/{len(dates)} weekdays; option sessions={len(options)}; failed={len(failed)}", flush=True)
        time.sleep(a.delay)
    if not options:
        raise RuntimeError("No NIFTY option data downloaded. Check NSE archive availability.")
    pd.concat(options, ignore_index=True).to_csv(outdir / "nifty50_options_daily.csv", index=False)
    pd.DataFrame(spot).drop_duplicates("date").sort_values("date").to_csv(outdir / "nifty50_daily.csv", index=False)
    pd.DataFrame(failed).to_csv(outdir / "download_failures.csv", index=False)
    print(f"Completed: option sessions={len(options)}, contracts={sum(len(x) for x in options)}, failed dates={len(failed)}")


if __name__ == "__main__":
    main()
