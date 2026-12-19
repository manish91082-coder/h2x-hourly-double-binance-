"""Restricted hindsight benchmark, not a universal bound or trading signal."""
import math
import json
import argparse
from pathlib import Path
from .historical_backtest import _load_candles, INTERVAL_MS

def benchmark(bars, initial=10., allocation=.5, minimum=5., friction=.0003, fee=.001):
    if not bars or any(len(v)!=60 for v in bars.values()):
        raise ValueError("expected complete hour")
    if not all(math.isfinite(x) for x in (initial,allocation,minimum,friction,fee)) or not (initial>0 and 0<allocation<=1 and minimum>0 and 0<=friction<1 and 0<=fee<1):
        raise ValueError("invalid policy")
    cash=initial
    trades=0
    for i in range(60):
        budget=cash*allocation
        best=cash
        for rows in bars.values():
            o,c=float(rows[i]["open"]),float(rows[i]["close"])
            if not (math.isfinite(o) and math.isfinite(c) and o>0 and c>0):
                raise ValueError("invalid prices")
            q=budget/(o*(1+friction)*(1+fee))
            if q*o*(1+friction)<minimum or q*c*(1-friction)<minimum:
                continue
            ending=cash-budget+q*c*(1-friction)*(1-fee)
            best=max(best,ending)
        trades+=best>cash
        cash=best
    return {"multiple":cash/initial,"trades":trades}

def run(manifest,data_dir):
    m=json.loads(Path(manifest).read_text())
    if m["quality_gate"]!="PASS":
        raise ValueError("quality gate")
    start,end=int(m["evaluation_start_time_ms"]),int(m["end_time_ms_exclusive"])
    if end<=start or (end-start)%(60*INTERVAL_MS):
        raise ValueError("invalid interval")
    data={}
    for s in m["symbols_valid"]:
        rows=[x for x in _load_candles(Path(data_dir)/f"{s}.jsonl.gz") if start<=int(x["open_time_ms"])<end]
        if len(rows)!=(end-start)//INTERVAL_MS or any(int(x["open_time_ms"])!=start+i*INTERVAL_MS for i,x in enumerate(rows)):
            raise ValueError("incomplete data")
        data[s]=rows
    cycles=[]
    for i in range(0,(end-start)//INTERVAL_MS,60):
        bars={s:v[i:i+60] for s,v in data.items()}
        cycles.append({"start_ms":start+i*INTERVAL_MS,**benchmark(bars)})
    return {"mode":"RESTRICTED_NONCAUSAL_SINGLE_MINUTE","hours":len(cycles),"hits":sum(x["multiple"]>=2 for x in cycles),"max_multiple":max(x["multiple"] for x in cycles),"cycles":cycles,"live_orders":0}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--manifest",required=True)
    p.add_argument("--data-dir",required=True)
    p.add_argument("--output",required=True)
    a=p.parse_args()
    result=run(a.manifest,a.data_dir)
    Path(a.output).write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!="cycles"}))
