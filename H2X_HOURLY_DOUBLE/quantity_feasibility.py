"""Offline current-filter sensitivity; not historical execution evidence."""
from decimal import Decimal, ROUND_FLOOR

def assess(equity, price, filters, allocation="0.5", fee="0.001"):
    D=lambda x: Decimal(str(x))
    e,p,a,f=map(D,(equity,price,allocation,fee))
    if not all(x.is_finite() for x in (e,p,a,f)) or not (e>0 and p>0 and 0<a<=1 and 0<=f<1):
        raise ValueError("invalid inputs")
    lot=filters["LOT_SIZE"]
    step,lo,hi=map(D,(lot["stepSize"],lot["minQty"],lot["maxQty"]))
    ns=[filters[k] for k in ("MIN_NOTIONAL","NOTIONAL") if k in filters]
    if not ns:
        raise ValueError("missing notional evidence")
    minimum=max(D(x["minNotional"]) for x in ns)
    maximum=D(filters["NOTIONAL"]["maxNotional"]) if "NOTIONAL" in filters else None
    vals=[step,lo,hi,minimum]+([maximum] if maximum is not None else [])
    if not all(x.is_finite() and x>0 for x in vals) or hi<lo or (maximum is not None and maximum<minimum):
        raise ValueError("invalid filters")
    budget=e*a
    cap=min(budget/(p*(1+f)),hi)
    if maximum is not None:
        cap=min(cap,maximum/p)
    q=(cap/step).to_integral_value(rounding=ROUND_FLOOR)*step
    n=q*p
    return {"quantity":str(q),"notional":str(n),"fee":str(n*f),
            "residual_cash":str(e-n*(1+f)),
            "modeled_gate_pass":q>=lo and n>=minimum and n*(1+f)<=budget,
            "historical_applicability":"UNVERIFIED","execution_verified":False}
