"""Research-only capital reconciliation; missing hours invalidate the daily path."""
from math import isfinite, log, exp

def reconcile(hours, initial=10.):
    if not isfinite(initial) or initial<=0 or len(hours)!=24:
        raise ValueError("requires positive capital and 24 hours")
    capital=initial
    path=[]
    start=hours[0]["start_ms"]
    if start%3600000:
        raise ValueError("unaligned start")
    for i,h in enumerate(hours):
        if h["start_ms"]!=start+i*3600000 or h["end_ms"]!=start+(i+1)*3600000:
            raise ValueError("noncontiguous hour")
        f=h.get("factor")
        if f is not None and (not isfinite(f) or f<0):
            raise ValueError("invalid factor")
        if not h.get("full_path_verified",False) or f is None or capital is None:
            capital=None
        else:
            capital*=f
            if not isfinite(capital):
                raise ValueError("capital overflow")
        target=initial*2**(i+1)
        remaining=23-i
        path.append({"hour":i+1,"capital":capital,"reference":target,
                     "target_ratio":None if capital is None else capital/target,
                     "remaining_geometric_factor":exp((log(initial*2**24)-log(capital))/remaining) if remaining and capital is not None and capital>0 else None})
    return {"hours":path,"ending_capital":capital,"daily_reference":initial*2**24,
            "full_path_verified":capital is not None,"executable_return_verified":False}
