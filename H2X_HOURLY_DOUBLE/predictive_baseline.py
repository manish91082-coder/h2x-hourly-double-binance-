"""Offline prediction benchmark, not an execution or profitability model."""
import math
import statistics

def benchmark(train,test,horizon=60):
    def pairs(rows):
        for r in rows:
            y=r["outcome"]
            if y["horizon_seconds"]!=horizon:
                continue
            x=r["features"].get("return_60s")
            z=y.get("print_return")
            if x is not None and z is not None and math.isfinite(x) and math.isfinite(z):
                yield x,z
    if not train or not test:
        raise ValueError("empty partition")
    if max(r["outcome"]["label_available_at_ms"] for r in train)>=min(r["feature_time_ms"] for r in test):
        raise ValueError("chronological leakage")
    a=list(pairs(train))
    b=list(pairs(test))
    if len(a)<2 or not b:
        raise ValueError("insufficient valid observations")
    mx=statistics.mean(x for x,y in a)
    my=statistics.mean(y for x,y in a)
    den=sum((x-mx)**2 for x,y in a)
    slope=sum((x-mx)*(y-my) for x,y in a)/den if den else 0
    models={"zero":lambda x:0,"train_mean":lambda x:my,"persistence":lambda x:x,"linear":lambda x:my+slope*(x-mx)}
    return {"train_valid":len(a),"test_valid":len(b),"horizon_seconds":horizon,"executable_return_verified":False,
            "models":{k:{"mae":statistics.mean(abs(fn(x)-y) for x,y in b),
                         "mse":statistics.mean((fn(x)-y)**2 for x,y in b)} for k,fn in models.items()}}
