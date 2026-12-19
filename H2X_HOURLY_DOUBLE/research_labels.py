"""Offline outcome labels only; print returns are not executable returns."""
from math import isfinite

def labels(rows, horizons=(60,300)):
    if any(h<=0 or h%5 for h in horizons):
        raise ValueError("invalid horizon")
    prices={}
    previous=None
    for row in rows:
        t=int(row["available_at_ms"])
        if previous is not None and t!=previous+5000:
            raise ValueError("noncontiguous bins")
        previous=t
        p=row["last_print"]
        p=float(p) if p is not None else None
        if p is not None and (not isfinite(p) or p<=0):
            raise ValueError("invalid print")
        prices[t]=p
    for t,p in prices.items():
        if t%60000:
            continue
        for h in horizons:
            end=t+h*1000
            if end not in prices:
                continue
            q=prices[end]
            yield {"feature_time_ms":t,"label_available_at_ms":end,
                   "horizon_seconds":h,"print_return":q/p-1 if p is not None and q is not None else None,
                   "executable_return_verified":False}
