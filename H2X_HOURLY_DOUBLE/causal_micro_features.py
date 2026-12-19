"""Trailing print features, not executable prices or predictive claims."""
from collections import deque
from math import log, sqrt, isfinite

def extract(rows):
    window=deque(maxlen=13)
    last=None
    for row in rows:
        t=int(row["available_at_ms"])
        if t%5000 or (last is not None and t!=last+5000):
            raise ValueError("noncontiguous bins")
        last=t
        p=float(row["last_print"]) if row["last_print"] is not None else None
        b,s=float(row["buy_quote_volume"]),float(row["sell_quote_volume"])
        n=int(row["aggregate_trade_count"])
        if not all(isfinite(x) and x>=0 for x in (b,s,n)) or (p is not None and (not isfinite(p) or p<=0)):
            raise ValueError("invalid features")
        window.append((p,b,s,n))
        if t%60000 or len(window)<13:
            continue
        w=list(window)
        out={"available_at_ms":t,"executable_quote_verified":False}
        for k in (1,3,6,12):
            a,z=w[-k-1][0],w[-1][0]
            out[f"return_{5*k}s"]=z/a-1 if a is not None and z is not None else None
        prices=[x[0] for x in w]
        out["realized_volatility_60s"]=sqrt(sum(log(z/a)**2 for a,z in zip(prices,prices[1:]))) if all(p is not None for p in prices) else None
        buy=sum(x[1] for x in w[1:])
        sell=sum(x[2] for x in w[1:])
        out["quote_volume_60s"]=buy+sell
        out["imbalance_60s"]=(buy-sell)/(buy+sell) if buy+sell else None
        out["aggregate_count_60s"]=sum(x[3] for x in w[1:])
        out["nonempty_bins_60s"]=sum(x[0] is not None for x in w[1:])
        yield out
