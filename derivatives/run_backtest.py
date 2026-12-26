import argparse
from options_strategy import load_inputs, run_backtest, write_results

p = argparse.ArgumentParser()
p.add_argument("--spot", required=True)
p.add_argument("--options", required=True)
p.add_argument("--output", default="derivatives/results")
a = p.parse_args()
spot, options = load_inputs(a.spot, a.options)
summary, trades, equity = run_backtest(spot, options)
write_results(summary, trades, equity, a.output)
print(summary)
