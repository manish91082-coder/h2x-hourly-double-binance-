"""Current-filter counterfactual on historical prices; never historical execution proof."""
import argparse
import json
from pathlib import Path
from decimal import Decimal as D
from .quantity_feasibility import assess
from .historical_backtest import _load_candles, INTERVAL_MS

def benchmark(bars, records):
    if not bars or any(len(v)!=60 for v in bars.values()):
        raise ValueError("incomplete hour")
    cash=D("10")
    trades=0
    for i in range(60):
        best=cash
        for s,rows in bars.items():
            rec=records.get(s,{})
            if rec.get("status")!="TRADING" or not rec.get("limit_order_filter_fields_present"):
                continue
            o=D(str(rows[i]["open"]))*D("1.0003")
            c=D(str(rows[i]["close"]))*D(".9997")
            if not c.is_finite() or c<=0:
                raise ValueError("invalid exit price")
            x=assess(cash,o,rec["filters"])
            if not x["modeled_gate_pass"]:
                continue
            q=D(x["quantity"])
            n=q*c
            fs=rec["filters"]
            if any(n<D(fs[k]["minNotional"]) for k in ("MIN_NOTIONAL","NOTIONAL") if k in fs):
                continue
            if "NOTIONAL" in fs and n>D(fs["NOTIONAL"]["maxNotional"]):
                continue
            best=max(best,D(x["residual_cash"])+n*D(".999"))
        trades+=best>cash
        cash=best
    return {"multiple":float(cash/10),"trades":trades}

def run(manifest,data_dir,evidence):
    m=json.loads(Path(manifest).read_text())
    e=json.loads(Path(evidence).read_text())
    if m["quality_gate"]!="PASS" or e["mode"]!="CURRENT_SNAPSHOT_ONLY":
        raise ValueError("evidence gate")
    start,end=int(m["evaluation_start_time_ms"]),int(m["end_time_ms_exclusive"])
    if end<=start or (end-start)%(60*INTERVAL_MS):
        raise ValueError("invalid interval")
    data={}
    for s in m["symbols_valid"]:
        rows=[x for x in _load_candles(Path(data_dir)/f"{s}.jsonl.gz") if start<=int(x["open_time_ms"])<end]
        if len(rows)!=(end-start)//INTERVAL_MS or any(int(x["open_time_ms"])!=start+i*INTERVAL_MS for i,x in enumerate(rows)):
            raise ValueError("incomplete data")
        data[s]=rows
    cycles=[{"start_ms":start+i*INTERVAL_MS,**benchmark({s:v[i:i+60] for s,v in data.items()},e["records"])} for i in range(0,(end-start)//INTERVAL_MS,60)]
    return {"mode":"CURRENT_FILTER_COUNTERFACTUAL_NONCAUSAL","hours":len(cycles),"hits":sum(x["multiple"]>=2 for x in cycles),"max_multiple":max(x["multiple"] for x in cycles),"hours_with_trades":sum(x["trades"]>0 for x in cycles),"cycles":cycles,"historical_execution_verified":False,"live_orders":0}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("manifest","data-dir","evidence","output"):
        p.add_argument("--"+k,required=True)
    a=p.parse_args()
    result=run(a.manifest,a.data_dir,a.evidence)
    Path(a.output).write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!="cycles"}))
