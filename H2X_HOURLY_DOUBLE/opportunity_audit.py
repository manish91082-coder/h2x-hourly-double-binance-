"""Offline research only; never submits orders."""
from math import isfinite
from H2X_HOURLY_DOUBLE.cost_sensitivity import factor, simulate

def evaluate(rows, horizon=60, fee_bps=10., spread_bps=5., slippage_bps=5.):
    groups={}
    seen=set()
    for r in rows:
        o=r["outcome"]
        if o["horizon_seconds"]!=horizon:
            continue
        t=r["feature_time_ms"]
        s=r["symbol"]
        if (t,s) in seen or o["label_available_at_ms"]!=t+horizon*1000:
            raise ValueError("duplicate or invalid maturity")
        seen.add((t,s))
        f=r["features"]
        if f["available_at_ms"]!=t:
            raise ValueError("feature timestamp mismatch")
        score=f.get("return_60s")
        if score is not None and isfinite(score):
            groups.setdefault(t,[]).append((s,score,o))
    trades=[]
    missing=0
    next_time=-1
    for t, candidates in sorted(groups.items()):
        if t<next_time:
            continue
        s,score,o=min(candidates,key=lambda x:(-x[1],x[0]))
        if factor(score,fee_bps,spread_bps,slippage_bps)<=1:
            continue
        next_time=t+horizon*1000
        y=o.get("print_return")
        if y is None or not isfinite(y):
            missing+=1
            continue
        trades.append({"entry_ms":t,"exit_ms":next_time,"print_return":y})
    result=simulate(trades,fee_bps=fee_bps,spread_bps=spread_bps,slippage_bps=slippage_bps)
    return {"selected":len(trades)+missing,"missing_selected_outcomes":missing,
            "complete_case_diagnostic":result,"full_path_verified":missing==0,
            "executable_return_verified":False,"rule":"past_60s_momentum_fixed_cost_gate"}
