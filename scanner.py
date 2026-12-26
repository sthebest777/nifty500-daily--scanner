import io
import zipfile
import datetime as dt
import requests
import pandas as pd

# Official Nifty 500 constituent list and NSE end-of-day CM UDiFF Bhavcopy.
CONSTITUENTS_URLS = [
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
SESSION = requests.Session()
SESSION.headers.update(HEADERS)


def get_constituents():
    last_error = None
    df = None
    for url in CONSTITUENTS_URLS:
        try:
            response = SESSION.get(url, timeout=30)
            response.raise_for_status()
            # The official constituent CSV starts directly with its column header.
            candidate = pd.read_csv(io.BytesIO(response.content), skip_blank_lines=True)
            candidate.columns = [str(col).strip() for col in candidate.columns]
            if "Symbol" not in candidate.columns or "Company Name" not in candidate.columns:
                raise RuntimeError(f"Unexpected constituent CSV columns: {list(candidate.columns)}")
            df = candidate
            break
        except Exception as exc:
            last_error = exc
    if df is None:
        raise RuntimeError(f"Unable to retrieve/parse official NSE Nifty 500 constituent list: {last_error}")
    symbol_col = "Symbol"
    name_col = "Company Name"
    if not symbol_col:
        raise RuntimeError(f"Could not identify Symbol column in constituents CSV. Columns: {list(df.columns)}")
    result = df[[symbol_col] + ([name_col] if name_col else [])].copy()
    result.columns = ["symbol"] + (["company"] if name_col else [])
    result["symbol"] = result["symbol"].astype(str).str.strip()
    if "company" not in result:
        result["company"] = ""
    result = result[result["symbol"].ne("")].drop_duplicates("symbol")
    if len(result) < 450:
        raise RuntimeError(f"Constituent list unexpectedly contains only {len(result)} stocks; refusing to publish incomplete scan.")
    return result


def download_bhavcopy(day):
    date_text = day.strftime("%Y%m%d")
    filename = f"BhavCopy_NSE_CM_0_0_0_{date_text}_F_0000.csv.zip"
    last_error = None
    for base in BHAVCOPY_BASES:
        try:
            response = SESSION.get(base + filename, timeout=30)
            if response.status_code == 404:
                continue
            response.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                csv_names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
                if not csv_names:
                    raise RuntimeError(f"No CSV inside {filename}")
                df = pd.read_csv(archive.open(csv_names[0]))
                df.columns = [c.strip() for c in df.columns]
                required = {"TckrSymb", "SctySrs", "ClsPric", "TtlTradgVol"}
                if not required.issubset(df.columns):
                    raise RuntimeError(f"Unexpected NSE Bhavcopy columns: {list(df.columns)}")
                df = df[df["SctySrs"].astype(str).str.strip().eq("EQ")].copy()
                df["symbol"] = df["TckrSymb"].astype(str).str.strip()
                df["close"] = pd.to_numeric(df["ClsPric"], errors="coerce")
                df["volume"] = pd.to_numeric(df["TtlTradgVol"], errors="coerce")
                df["date"] = pd.Timestamp(day)
                return df[["date", "symbol", "close", "volume"]].dropna()
        except Exception as exc:
            last_error = exc
    if last_error:
        raise RuntimeError(f"Unable to download/parse NSE bhavcopy for {day}: {last_error}")
    return None


def collect_history(days_back=45):
    frames = []
    successful_days = []
    today = dt.date.today()
    for offset in range(1, days_back + 1):
        day = today - dt.timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        try:
            frame = download_bhavcopy(day)
            if frame is not None and not frame.empty:
                frames.append(frame)
                successful_days.append(day.isoformat())
        except Exception as exc:
            print(f"WARNING: {exc}")
    if not frames:
        raise RuntimeError("No NSE bhavcopy files could be downloaded. NSE may be temporarily blocking automated requests.")
    history = pd.concat(frames, ignore_index=True)
    history = history.drop_duplicates(["date", "symbol"]).sort_values(["symbol", "date"])
    return history, successful_days


def price_data_quality_reason(latest_close, previous_close, dma21):
    """Return a review reason for likely corporate-action or price-history discontinuities.

    This is a conservative quarantine, not an automatic price adjustment.
    """
    values = [latest_close, previous_close, dma21]
    if any(pd.isna(v) or float(v) <= 0 for v in values):
        return "Non-positive or invalid close/average detected."
    day_ratio = float(latest_close) / float(previous_close)
    trend_ratio = float(latest_close) / float(dma21)
    if day_ratio < 0.65 or day_ratio > 1.35:
        return f"One-session price discontinuity ({day_ratio:.2f}x previous close); verify split/bonus or source data."
    if trend_ratio < 0.67 or trend_ratio > 1.50:
        return f"Latest close is {trend_ratio:.2f}x the 21 DMA; possible corporate-action adjustment or bad historical price."
    return None


def build_signals(constituents, history):
    market_dates = sorted(history["date"].drop_duplicates().tolist())
    if len(market_dates) < 22:
        raise RuntimeError(f"Only {len(market_dates)} NSE sessions downloaded; at least 22 are needed.")
    latest_market_date = market_dates[-1]
    previous_market_date = market_dates[-2]
    merged = history.merge(constituents, on="symbol", how="inner")
    rows = []
    for _, constituent in constituents.iterrows():
        symbol = constituent["symbol"]
        company = constituent.get("company", "")
        group = merged[merged["symbol"].eq(symbol)].sort_values("date").drop_duplicates("date").tail(30).copy()
        # Keep every official constituent visible in the output, including those
        # missing the latest session or sufficient history.
        if len(group) < 22 or group.iloc[-1]["date"] != latest_market_date or group.iloc[-2]["date"] != previous_market_date:
            rows.append({
                "signal": "INSUFFICIENT DATA", "symbol": symbol, "company": company,
                "date": latest_market_date.date().isoformat(),
                "close": None, "dma10": None, "dma21": None, "volume": None,
                "avg_volume20": None, "volume_ratio": None,
                "reason": "Missing latest/prior NSE session data or fewer than 22 usable sessions."
            })
            continue
        group["sma10"] = group["close"].rolling(10).mean()
        group["sma21"] = group["close"].rolling(21).mean()
        # Compare today's volume with the PREVIOUS 20 sessions, excluding today.
        group["avgvol20"] = group["volume"].shift(1).rolling(20).mean()
        latest = group.iloc[-1]
        previous = group.iloc[-2]
        if pd.isna(latest["avgvol20"]) or pd.isna(previous["sma10"]) or pd.isna(previous["sma21"]):
            rows.append({
                "signal": "INSUFFICIENT DATA", "symbol": symbol, "company": company,
                "date": latest_market_date.date().isoformat(),
                "close": None, "dma10": None, "dma21": None, "volume": None,
                "avg_volume20": None, "volume_ratio": None,
                "reason": "Insufficient valid price or volume history for indicator calculation."
            })
            continue
        crossed_up = previous["sma10"] <= previous["sma21"] and latest["sma10"] > latest["sma21"]
        crossed_down = previous["sma10"] >= previous["sma21"] and latest["sma10"] < latest["sma21"]
        above_both = latest["close"] > latest["sma10"] and latest["close"] > latest["sma21"]
        below_both = latest["close"] < latest["sma10"] and latest["close"] < latest["sma21"]
        volume_ratio = latest["volume"] / latest["avgvol20"] if latest["avgvol20"] else 0
        quality_reason = price_data_quality_reason(latest["close"], previous["close"], latest["sma21"])
        if quality_reason:
            rows.append({
                "signal": "DATA QUALITY REVIEW", "symbol": symbol, "company": company,
                "date": latest["date"].date().isoformat(),
                "close": round(float(latest["close"]), 2),
                "dma10": round(float(latest["sma10"]), 2),
                "dma21": round(float(latest["sma21"]), 2),
                "volume": int(latest["volume"]),
                "avg_volume20": round(float(latest["avgvol20"]), 0),
                "volume_ratio": round(float(volume_ratio), 2),
                "reason": quality_reason,
            })
            continue
        if crossed_up and above_both and volume_ratio >= 1.2:
            signal = "BUY"
            reason = "10 DMA crossed above 21 DMA; close above both averages; volume is at least 1.2x its 20-session average."
        elif crossed_down:
            signal = "SELL REVIEW"
            reason = "10 DMA crossed below 21 DMA."
        elif below_both:
            signal = "SELL REVIEW"
            reason = "Latest close is below both 10 DMA and 21 DMA."
        elif latest["sma10"] > latest["sma21"] and above_both:
            signal = "HOLD"
            reason = "10 DMA is above 21 DMA and close is above both averages; fresh BUY conditions are not all met."
        else:
            signal = "NO ACTION"
            reason = "BUY, HOLD and SELL REVIEW conditions are not met."
        rows.append({
            "signal": signal, "symbol": symbol, "company": latest.get("company", ""),
            "date": latest["date"].date().isoformat(),
            "close": round(float(latest["close"]), 2),
            "dma10": round(float(latest["sma10"]), 2),
            "dma21": round(float(latest["sma21"]), 2),
            "volume": int(latest["volume"]),
            "avg_volume20": round(float(latest["avgvol20"]), 0),
            "volume_ratio": round(float(volume_ratio), 2),
            "reason": reason,
        })
    return pd.DataFrame(rows)


def main():
    print("Downloading official Nifty 500 constituent list...")
    constituents = get_constituents()
    print(f"Constituents loaded: {len(constituents)}")
    print("Downloading recent NSE CM UDiFF bhavcopies...")
    history, dates = collect_history()
    signals = build_signals(constituents, history)
    covered = int((signals["signal"] != "INSUFFICIENT DATA").sum()) if not signals.empty else 0
    insufficient = signals[signals["signal"] == "INSUFFICIENT DATA"]
    latest_date = history["date"].max().date().isoformat()
    if covered < 450:
        raise RuntimeError(f"Only {covered} constituents have usable latest-session data; refusing to issue a misleading report.")
    signals.to_csv("daily_signals.csv", index=False)
    # A separate file containing BUY signals only, for the dedicated email.
    buy_signals = signals[signals["signal"].eq("BUY")].copy()
    buy_signals.to_csv("buy_signals.csv", index=False)
    print(f"BUY signals found: {len(buy_signals)}")
    order = {"BUY": 0, "SELL REVIEW": 1, "DATA QUALITY REVIEW": 2, "HOLD": 3, "NO ACTION": 4, "INSUFFICIENT DATA": 5}
    signals["_order"] = signals["signal"].map(order)
    signals = signals.sort_values(["_order", "symbol"])
    lines = [
        "# Nifty 500 Daily Moving Average Scan",
        "",
        f"- Data date: **{latest_date}**",
        f"- Constituents in official list: **{len(constituents)}**",
        f"- Constituents with sufficient usable history: **{covered}**",
        f"- Constituents with insufficient/missing data: **{len(insufficient)}**",
        f"- NSE bhavcopy sessions downloaded: **{len(dates)}**",
        f"- Source: NSE CM UDiFF Bhavcopy; constituents: NSE Indices Nifty 500 CSV",
        "",
        "## Signal counts",
        "",
    ]
    for label in ["BUY", "SELL REVIEW", "DATA QUALITY REVIEW", "HOLD", "NO ACTION", "INSUFFICIENT DATA"]:
        lines.append(f"- **{label}:** {int((signals['signal'] == label).sum())}")
    for label in ["BUY", "SELL REVIEW", "DATA QUALITY REVIEW", "HOLD"]:
        lines += ["", f"## {label}", ""]
        subset = signals[signals["signal"] == label]
        if subset.empty:
            lines.append("None.")
        else:
            for _, r in subset.iterrows():
                lines.append(
                    f"- **{r['symbol']}** ({r['company']}) — Close ₹{r['close']:.2f}; "
                    f"10 DMA ₹{r['dma10']:.2f}; 21 DMA ₹{r['dma21']:.2f}; "
                    f"Volume {r['volume']:,}; 20-session avg {r['avg_volume20']:,.0f}; "
                    f"ratio {r['volume_ratio']:.2f}x. {r['reason']}"
                )
    lines += ["", "## Missing / insufficient data", ""]
    if insufficient.empty:
        lines.append("None.")
    else:
        for _, r in insufficient.iterrows():
            lines.append(f"- **{r['symbol']}** ({r['company']}): {r['reason']}")
    lines += ["", "## Coverage note", "", "The report accounts for every constituent in the downloaded official list. BUY volume comparison uses the latest session volume divided by the average volume of the PREVIOUS 20 sessions, excluding the latest session. Stocks marked INSUFFICIENT DATA are not assigned a trading signal. Signals are technical screening outputs, not investment advice."]
    with open("daily_report.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Report created for {latest_date}; coverage {covered}/{len(constituents)}.")


if __name__ == "__main__":
    main()
