"""Hindsight-only relaxed spot opportunity bound; never a trading signal."""
import argparse
import json
import math
import statistics
from pathlib import Path
from .historical_backtest import _load_candles, INTERVAL_MS


def hourly_bound(bars_by_symbol, friction=0.0, fee=0.0):
    """Relaxed full-capital switching at minute boundaries, low-to-high fills.
    Ignores intrabar order, liquidity, quantity filters and risk limits.
    Not a bound for leverage or multiple round trips within one minute.
    """
    if not bars_by_symbol or not (0 <= friction < 1 and 0 <= fee < 1):
        raise ValueError("invalid inputs")
    if any(len(bars) != 60 for bars in bars_by_symbol.values()):
        raise ValueError("expected 60 bars per symbol")
    cash = 1.0
    holdings = {s: 0.0 for s in bars_by_symbol}
    for i in range(60):
        prices = {}
        for s, bars in bars_by_symbol.items():
            low, high = float(bars[i]["low"]), float(bars[i]["high"])
            if not (math.isfinite(low) and math.isfinite(high) and 0 < low <= high):
                raise ValueError("invalid price range")
            prices[s] = (low, high)
        # Allow a prior holding to sell at this minute's high and switch
        # into another asset at this minute's low, a deliberately relaxed ordering.
        sell = (1-friction)*(1-fee)
        buy = (1+friction)*(1+fee)
        available = max(cash, max(holdings[s]*prices[s][1]*sell for s in holdings))
        holdings = {s: max(holdings[s], available/(prices[s][0]*buy)) for s in holdings}
        cash = max(available, max(holdings[s]*prices[s][1]*sell for s in holdings))
    return cash


def chronological_oracle(bars_by_symbol, friction=0.0, fee=0.0):
    """Noncausal open/close benchmark, one position, no same-minute reentry."""
    if not bars_by_symbol or not (0 <= friction < 1 and 0 <= fee < 1):
        raise ValueError("invalid inputs")
    if any(len(bars) != 60 for bars in bars_by_symbol.values()):
        raise ValueError("expected 60 bars per symbol")
    cash = 1.0
    holdings = {s: 0.0 for s in bars_by_symbol}
    buy = (1+friction)*(1+fee)
    sell = (1-friction)*(1-fee)
    for i in range(60):
        next_cash = cash
        next_holdings = {}
        for s, bars in bars_by_symbol.items():
            o, c = float(bars[i]["open"]), float(bars[i]["close"])
            if not (math.isfinite(o) and math.isfinite(c) and o > 0 and c > 0):
                raise ValueError("invalid execution price")
            units = max(holdings[s], cash/(o*buy))
            next_holdings[s] = units
            next_cash = max(next_cash, units*c*sell, holdings[s]*o*sell)
        cash, holdings = next_cash, next_holdings
    return cash


def run(manifest_path, data_dir):
    m = json.loads(Path(manifest_path).read_text())
    if m["quality_gate"] != "PASS":
        raise ValueError("dataset quality gate failed")
    start, end = int(m["evaluation_start_time_ms"]), int(m["end_time_ms_exclusive"])
    if end <= start or (end-start) % (60*INTERVAL_MS):
        raise ValueError("invalid evaluation interval")
    data = {}
    for s in m["symbols_valid"]:
        rows = [x for x in _load_candles(Path(data_dir)/f"{s}.jsonl.gz")
                if start <= int(x["open_time_ms"]) < end]
        if len(rows) != (end-start)//INTERVAL_MS or int(rows[0]["open_time_ms"]) != start:
            raise ValueError("incomplete evaluation data")
        data[s] = rows
    cycles = []
    for i in range(0, (end-start)//INTERVAL_MS, 60):
        bars = {s: rows[i:i+60] for s, rows in data.items()}
        cycles.append({"start_ms":start+i*INTERVAL_MS,
                       "frictionless_relaxed_multiple":hourly_bound(bars),
                       "costed_relaxed_multiple":hourly_bound(bars, 0.0003, 0.001),
                       "chronological_multiple":chronological_oracle(bars),
                       "chronological_costed_multiple":chronological_oracle(bars, 0.0003, 0.001)})
    keys = ("frictionless_relaxed_multiple", "costed_relaxed_multiple",
            "chronological_multiple", "chronological_costed_multiple")
    distributions = {}
    for key in keys:
        values = sorted(x[key] for x in cycles)
        distributions[key] = {
            "min": values[0], "median": statistics.median(values),
            "p95_nearest_rank": values[math.ceil(.95*len(values))-1],
            "p99_nearest_rank": values[math.ceil(.99*len(values))-1],
            "max": values[-1],
            "threshold_counts": {str(t):sum(v>=t for v in values)
                                 for t in (1.01,1.02,1.05,1.1,1.25,1.5,2.0)},
            "doubling_hours": [x for x in cycles if x[key]>=2],
        }
    return {"distributions":distributions, "mode":"NONCAUSAL_RELAXED_DIAGNOSTIC_ONLY", "symbols":len(data),
            "hours":len(cycles), "frictionless_hits":sum(x["frictionless_relaxed_multiple"]>=2 for x in cycles),
            "costed_hits":sum(x["costed_relaxed_multiple"]>=2 for x in cycles),
            "chronological_hits":sum(x["chronological_multiple"]>=2 for x in cycles),
            "chronological_costed_hits":sum(x["chronological_costed_multiple"]>=2 for x in cycles),
            "cycles":cycles, "live_orders":0}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", required=True)
    p.add_argument("--data-dir", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    report = run(a.manifest, a.data_dir)
    out = Path(a.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps({k:v for k,v in report.items() if k != "cycles"}))
