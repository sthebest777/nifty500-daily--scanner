from pathlib import Path
import pandas as pd
from paper_trading import smart_momentum_backtest as model

DATA = "nse-data"
BENCH = "nse-data/benchmark/NIFTY500.csv"

frames, bench, panel = model.prepare(DATA, BENCH)
print("DIAG benchmark sessions:", len(bench), "range:", bench.index.min(), bench.index.max(), flush=True)
print("DIAG stock frames:", len(frames), "panel rows:", len(panel), "panel dates dtype:", panel.date.dtype, flush=True)

signals = model.make_signals(frames, bench, panel, setup="both", top_pct=0.30)
print("DIAG signal dates:", len(signals), "signal rows:", sum(len(v) for v in signals.values()), flush=True)
print("DIAG sample signal date types:", [type(x).__name__ for x in list(signals)[:3]], flush=True)
print("DIAG benchmark index types:", [type(x).__name__ for x in list(bench.index[:3])], flush=True)

dates = list(bench.index)
next_dates = {dates[i]: dates[i+1] for i in range(len(dates)-1)}
counts = {"signals": 0, "next_benchmark_date": 0, "stock_bar": 0, "gap_ok": 0, "positive_risk": 0, "qty_positive": 0}
examples = []
for signal_date, picks in signals.items():
    for pick in picks:
        counts["signals"] += 1
        entry_date = next_dates.get(signal_date)
        if entry_date is None:
            continue
        counts["next_benchmark_date"] += 1
        f = frames.get(pick["symbol"])
        if f is None or entry_date not in f.index:
            continue
        counts["stock_bar"] += 1
        bar = f.loc[entry_date]
        entry = float(bar.open)
        if entry <= 0 or entry > pick["signal_close"] * (1 + model.GAP_LIMIT):
            continue
        counts["gap_ok"] += 1
        risk = entry - pick["stop"]
        if risk <= 0:
            continue
        counts["positive_risk"] += 1
        qty = min(int(model.RISK_PER_TRADE / risk), int(model.MAX_ALLOCATION / entry))
        if qty <= 0:
            continue
        counts["qty_positive"] += 1
        if len(examples) < 10:
            examples.append((str(signal_date.date()), pick["symbol"], str(entry_date.date()), round(entry,2), round(risk,2), qty))
print("DIAG entry funnel:", counts, flush=True)
print("DIAG sample feasible entries:", examples, flush=True)

result = model.run(DATA, BENCH, "2019-10-01", "2023-12-31", setup="both", top_pct=0.30, target_r=2.5)
print("DIAG one-period run:", result, flush=True)
