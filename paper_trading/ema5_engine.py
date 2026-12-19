"""5 EMA short-only intraday paper trader. Yahoo Finance 5m data; simulation only."""
from __future__ import annotations
import datetime as dt, json, math, time
from pathlib import Path
from zoneinfo import ZoneInfo
import pandas as pd
import requests
import yfinance as yf

ROOT=Path(__file__).resolve().parent
STATE_FILE=ROOT/"ema5_state.json"
IST=ZoneInfo("Asia/Kolkata")
INITIAL_CAPITAL=100000.0
RISK_FRACTION=0.01
MAX_POSITIONS=5
MAX_ALLOCATION=0.20
REWARD_RISK=3.0
COST_RATE=0.001
NO_NEW_ENTRIES=dt.time(15,0)
SQUARE_OFF=dt.time(15,20)
URLS=["https://archives.nseindia.com/content/indices/ind_nifty500list.csv","https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"]
HEADERS={"User-Agent":"Mozilla/5.0 Chrome/120 Safari/537.36","Referer":"https://www.nseindia.com/"}

def empty_state():
    return {"initial_capital":INITIAL_CAPITAL,"cash":INITIAL_CAPITAL,"alerts":{},"open_positions":[],"trades":[],"last_bar":{}}

def load_state():
    state=empty_state()
    if STATE_FILE.exists(): state.update(json.loads(STATE_FILE.read_text(encoding="utf-8")))
    return state

def save_state(state):
    STATE_FILE.write_text(json.dumps(state,indent=2,sort_keys=True),encoding="utf-8")

def get_symbols():
    errors=[]
    for url in URLS:
        try:
            r=requests.get(url,headers=HEADERS,timeout=25); r.raise_for_status()
            df=pd.read_csv(pd.io.common.BytesIO(r.content))
            symbols=sorted(set(df["Symbol"].dropna().astype(str).str.strip()))
            if len(symbols)<450: raise ValueError(f"Only {len(symbols)} symbols returned")
            return [s+".NS" for s in symbols]
        except Exception as e: errors.append(str(e))
    raise RuntimeError("Cannot load NSE Nifty 500 list: "+" | ".join(errors))

def normalise(raw,ticker):
    if raw is None or raw.empty: return pd.DataFrame()
    if isinstance(raw.columns,pd.MultiIndex):
        if ticker in raw.columns.get_level_values(0): raw=raw[ticker]
        elif ticker in raw.columns.get_level_values(-1): raw=raw.xs(ticker,axis=1,level=-1)
        else: return pd.DataFrame()
    if not {"Open","High","Low","Close"}.issubset(raw.columns): return pd.DataFrame()
    out=raw[["Open","High","Low","Close"]].copy()
    out.columns=["open","high","low","close"]
    out=out.dropna()
    if out.empty: return out
    idx=pd.DatetimeIndex(out.index)
    idx=idx.tz_localize(IST) if idx.tz is None else idx.tz_convert(IST)
    out.index=idx
    for c in out.columns: out[c]=pd.to_numeric(out[c],errors="coerce")
    return out.dropna().loc[lambda x: ~x.index.duplicated(keep="last")].sort_index()

def download_data(symbols):
    result={}
    for start in range(0,len(symbols),40):
        batch=symbols[start:start+40]
        try:
            raw=yf.download(tickers=batch,period="1d",interval="5m",group_by="ticker",auto_adjust=False,prepost=False,threads=True,progress=False,timeout=25)
            for ticker in batch:
                frame=normalise(raw,ticker)
                if not frame.empty: result[ticker]=frame
        except Exception as e: print(f"Yahoo batch warning: {e}")
        time.sleep(1)
    return result

def completed_bar(ts,now):
    t=ts.to_pydatetime() if hasattr(ts,"to_pydatetime") else ts
    t=t.replace(tzinfo=IST) if t.tzinfo is None else t.astimezone(IST)
    return t.date()==now.date() and t.time()>=dt.time(9,15) and t+dt.timedelta(minutes=5)<=now and (t+dt.timedelta(minutes=5)).time()<=dt.time(15,30)

def qualifies(bar):
    return float(bar["low"])>float(bar["ema5"])

def quantity(cash,entry,stop,capital=INITIAL_CAPITAL):
    risk=stop-entry
    if not all(math.isfinite(x) for x in (cash,entry,stop,capital)) or entry<=0 or risk<=0: return 0
    return max(0,min(math.floor(capital*RISK_FRACTION/risk),math.floor(cash/(entry*(1+COST_RATE))),math.floor(capital*MAX_ALLOCATION/entry)))

def close_position(state,pos,price,ts,reason):
    q=int(pos["quantity"]); entry=float(pos["entry_price"])
    buy_cost=entry*q*COST_RATE; sell_cost=float(price)*q*COST_RATE
    gross=(entry-float(price))*q; net=gross-buy_cost-sell_cost
    state["cash"]+=entry*q+gross-sell_cost
    trade={**pos,"exit_time":str(ts),"exit_price":round(float(price),2),"exit_reason":reason,"gross_pnl":round(gross,2),"estimated_costs":round(buy_cost+sell_cost,2),"net_pnl":round(net,2)}
    state["trades"].append(trade)
    return trade

def process_bar(state,symbol,bar,ts):
    stamp=ts.isoformat(); tm=ts.timetz().replace(tzinfo=None)
    alert=state["alerts"].get(symbol)
    pos=next((p for p in state["open_positions"] if p["symbol"]==symbol),None)
    if pos:
        opn,high,low,close=(float(bar[k]) for k in ("open","high","low","close"))
        stop,target=float(pos["stop_price"]),float(pos["target_price"])
        exit_data=(opn,"STOP_GAP") if opn>=stop else ((stop,"STOP_LOSS") if high>=stop else ((target,"TARGET") if low<=target else ((close,"INTRADAY_SQUARE_OFF") if tm>=SQUARE_OFF else None)))
        if exit_data:
            tr=close_position(state,pos,exit_data[0],stamp,exit_data[1]); state["open_positions"].remove(pos)
            return {"time":stamp,"symbol":symbol,"event":tr["exit_reason"],"price":tr["exit_price"],"detail":f"Net P&L ₹{tr['net_pnl']:.2f}"}
        pos["last_price"]=close
        return None
    if tm>=SQUARE_OFF:
        state["alerts"].pop(symbol,None); return None
    if alert:
        alow,ahigh=float(alert["low"]),float(alert["high"])
        if float(bar["low"])<alow:
            state["alerts"].pop(symbol,None)
            if tm>NO_NEW_ENTRIES: return {"time":stamp,"symbol":symbol,"event":"ENTRY_SKIPPED_LATE","price":alow,"detail":"After entry cutoff"}
            if len(state["open_positions"])>=MAX_POSITIONS: return {"time":stamp,"symbol":symbol,"event":"ENTRY_SKIPPED_MAX_POSITIONS","price":alow,"detail":"Position limit reached"}
            entry=min(float(bar["open"]),alow)
            q=quantity(float(state["cash"]),entry,ahigh,float(state["initial_capital"]))
            if q<1: return {"time":stamp,"symbol":symbol,"event":"ENTRY_SKIPPED_SIZE","price":entry,"detail":"Risk/capital sizing returned zero"}
            state["cash"]-=entry*q*(1+COST_RATE)
            risk=ahigh-entry; target=entry-REWARD_RISK*risk
            pos={"symbol":symbol,"alert_time":alert["time"],"entry_time":stamp,"entry_price":round(entry,2),"quantity":q,"stop_price":round(ahigh,2),"target_price":round(target,2),"last_price":float(bar["close"])}
            state["open_positions"].append(pos)
            if float(bar["high"])>=ahigh:
                tr=close_position(state,pos,ahigh,stamp,"STOP_ON_ENTRY_BAR"); state["open_positions"].remove(pos)
                return {"time":stamp,"symbol":symbol,"event":tr["exit_reason"],"price":tr["exit_price"],"detail":f"Same-bar stop; net P&L ₹{tr['net_pnl']:.2f}"}
            return {"time":stamp,"symbol":symbol,"event":"SHORT_ENTRY","price":entry,"detail":f"{q} shares; SL ₹{ahigh:.2f}; target ₹{target:.2f}"}
        if qualifies(bar):
            state["alerts"][symbol]={"time":stamp,"high":float(bar["high"]),"low":float(bar["low"]),"ema5":float(bar["ema5"])}
        else: state["alerts"].pop(symbol,None)
        return None
    if tm<=NO_NEW_ENTRIES and qualifies(bar):
        state["alerts"][symbol]={"time":stamp,"high":float(bar["high"]),"low":float(bar["low"]),"ema5":float(bar["ema5"])}
        return {"time":stamp,"symbol":symbol,"event":"ALERT","price":float(bar["low"]),"detail":f"Full candle above EMA5 {float(bar['ema5']):.2f}; wait for low break"}
    return None

def write_outputs(state,events,session_date):
    pd.DataFrame(events,columns=["time","symbol","event","price","detail"]).to_csv("5ema_signals.csv",index=False)
    pd.DataFrame(state["open_positions"]).to_csv("5ema_open_positions.csv",index=False)
    pd.DataFrame(state["trades"]).to_csv("5ema_trade_history.csv",index=False)
    closed=state["trades"]; positions=state["open_positions"]
    realised=sum(float(t["net_pnl"]) for t in closed)
    unrealised=sum((float(p["entry_price"])-float(p.get("last_price",p["entry_price"])))*int(p["quantity"])-(float(p["entry_price"])+float(p.get("last_price",p["entry_price"])))*int(p["quantity"])*COST_RATE for p in positions)
    equity=float(state["cash"])+sum(float(p["entry_price"])*int(p["quantity"]) for p in positions)+unrealised
    lines=["# Power of Stocks-style 5 EMA — Intraday Paper Report","",f"- Session: **{session_date}**","- Data: **Yahoo Finance free 5-minute candles** (may be delayed, incomplete or rate-limited)","- Mode: **SIMULATION ONLY — no broker connection or live orders**",f"- Starting capital: **₹{state['initial_capital']:,.2f}**",f"- Available cash: **₹{state['cash']:,.2f}**",f"- Estimated equity: **₹{equity:,.2f}**",f"- Realised net P&L: **₹{realised:,.2f}**",f"- Estimated open P&L: **₹{unrealised:,.2f}**",f"- Open shorts: **{len(positions)}/{MAX_POSITIONS}**",f"- Active alerts: **{len(state['alerts'])}**",f"- Closed trades: **{len(closed)}**","","## Rules","","- 5-minute candles; EMA5 calculated from close.","- Alert candle: entire range strictly above EMA5 (low > EMA5).","- If the next candle does not break alert low and is also fully above EMA5, it replaces the alert candle.","- Break below alert low triggers a simulated short; stop is alert candle high.","- Target is 3R; stop is assumed first if stop and target are both hit in one candle.","- Risk budget 1% of starting capital; max five simultaneous positions; 20% capital allocation cap per trade.","- All positions are squared off by 15:20; no overnight positions.",f"- Estimated transaction cost {COST_RATE:.2%} per side (illustrative, not broker-specific).","","## Events"]
    lines += [f"- {e['time']} — **{e['symbol']} {e['event']}** at ₹{e['price']:.2f}: {e['detail']}" for e in events] or ["- No new alerts or trades."]
    lines += ["","## Open positions"]+[f"- **{p['symbol']}** — short {p['quantity']} at ₹{p['entry_price']:.2f}; SL ₹{p['stop_price']:.2f}; target ₹{p['target_price']:.2f}; last ₹{p.get('last_price',p['entry_price']):.2f}." for p in positions]
    lines += ["","## Recent closed trades"]+[f"- **{t['symbol']}** — {t['entry_time']} to {t['exit_time']}; {t['exit_reason']}; net P&L ₹{t['net_pnl']:.2f}." for t in closed[-25:]]
    lines += ["","**Caution:** Yahoo Finance is an unofficial free source; data may be delayed or incomplete. Paper results do not establish profitability."]
    Path("5ema_report.md").write_text("\\n".join(lines),encoding="utf-8")

def main():
    now=dt.datetime.now(IST)
    if now.weekday()>=5 or not (dt.time(9,15)<=now.time()<=dt.time(15,30)):
        print(f"Outside NSE regular session: {now.isoformat()}"); return
    symbols=get_symbols(); print(f"Loaded {len(symbols)} Nifty 500 symbols")
    frames=download_data(symbols)
    if not frames: raise RuntimeError("Yahoo Finance returned no usable 5-minute candles; state unchanged")
    state=load_state(); events=[]; count=0
    for symbol,frame in frames.items():
        frame=frame.copy(); frame["ema5"]=frame["close"].ewm(span=5,adjust=False,min_periods=5).mean()
        last=state["last_bar"].get(symbol)
        for ts,row in frame.iterrows():
            if not completed_bar(ts,now): continue
            stamp=ts.isoformat()
            if last and stamp<=last: continue
            if pd.isna(row["ema5"]): state["last_bar"][symbol]=stamp; continue
            event=process_bar(state,symbol,row,ts)
            if event: events.append(event)
            state["last_bar"][symbol]=stamp; count+=1
    save_state(state); write_outputs(state,events,now.date().isoformat())
    print(f"5 EMA paper run: {len(frames)} symbols with data; {count} bars; {len(events)} events; {len(state['open_positions'])} open. SIMULATION ONLY.")

if __name__=="__main__": main()
