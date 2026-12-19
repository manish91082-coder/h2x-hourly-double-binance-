"""Noncausal transaction path audit, not a trading signal."""
import math
from .opportunity_bound import chronological_oracle


def reconstruct(bars, friction=.0003, fee=.001):
    expected = chronological_oracle(bars, friction, fee)
    cash = (1.0, [])
    holdings = {s:(0.0, []) for s in bars}
    buy, sell = (1+friction)*(1+fee), (1-friction)*(1-fee)
    for i in range(60):
        nc = cash
        nh = {}
        for s, rows in bars.items():
            o, c = float(rows[i]["open"]), float(rows[i]["close"])
            old = holdings[s]
            units = cash[0]/(o*buy)
            entry = (units, cash[1]+[{"side":"BUY","symbol":s,"minute":i,
                     "phase":"open","raw_price":o,"quantity":units,
                     "cash_before":cash[0],"cash_after":0.0,
                     "fee":units*o*(1+friction)*fee}])
            best = max(old, entry, key=lambda x:x[0])
            nh[s] = best
            for state, price, phase in ((best,c,"close"),(old,o,"open")):
                if state[0] <= 0:
                    continue
                proceeds = state[0]*price*sell
                candidate = (proceeds,state[1]+[{"side":"SELL","symbol":s,
                    "minute":i,"phase":phase,"raw_price":price,
                    "quantity":state[0],"cash_before":0.0,"cash_after":proceeds,
                    "fee":state[0]*price*(1-friction)*fee}])
                if proceeds > nc[0]:
                    nc = candidate
        cash, holdings = nc, nh
    if not math.isclose(cash[0], expected, rel_tol=1e-12):
        raise RuntimeError("oracle reconciliation failed")
    return {"mode":"HINDSIGHT_ONLY","multiple":cash[0],
            "transactions":cash[1],"fees_per_initial_unit":sum(x["fee"] for x in cash[1]),
            "reconciled":True}


if __name__ == "__main__":
    import argparse, json
    from pathlib import Path
    from .historical_backtest import _load_candles, INTERVAL_MS
    p=argparse.ArgumentParser()
    p.add_argument("--manifest",required=True)
    p.add_argument("--data-dir",required=True)
    p.add_argument("--output",required=True)
    a=p.parse_args()
    m=json.loads(Path(a.manifest).read_text())
    if m["quality_gate"]!="PASS":
        raise ValueError("quality gate")
    start=1797499320000
    if not int(m["evaluation_start_time_ms"])<=start<=int(m["end_time_ms_exclusive"])-60*INTERVAL_MS:
        raise ValueError("event outside evaluation window")
    bars={s:[x for x in _load_candles(Path(a.data_dir)/f"{s}.jsonl.gz")
             if start<=int(x["open_time_ms"])<start+60*INTERVAL_MS]
          for s in m["symbols_valid"]}
    result=reconstruct(bars)
    result["start_ms"]=start
    result["assets"]=sorted({x["symbol"] for x in result["transactions"]})
    result["live_orders"]=0
    out=Path(a.output)
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!="transactions"}))
