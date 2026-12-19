"""Offline public aggregate-trade features; prints are not executable quotes."""
from decimal import Decimal
from collections import deque

def reconstruct(rows, start_ms, end_ms):
    if start_ms%5000 or end_ms%5000 or end_ms<=start_ms:
        raise ValueError("unaligned interval")
    it=iter(rows)
    previous=None
    def advance():
        nonlocal previous
        row=next(it,None)
        if row is None:
            return None
        t=int(row["T"])
        aid=int(row["a"])
        p=Decimal(str(row["p"]))
        q=Decimal(str(row["q"]))
        if not isinstance(row["m"],bool) or not p.is_finite() or not q.is_finite() or min(p,q)<=0:
            raise ValueError("invalid trade")
        if not start_ms<=t<end_ms or (previous is not None and (t<previous[0] or aid!=previous[1]+1)):
            raise ValueError("trade ordering, gap or interval violation")
        previous=(t,aid)
        return t,p,q,row["m"]
    current=advance()
    history=deque(maxlen=12)
    for start in range(start_ms,end_ms,5000):
        stop=start+5000
        buy=sell=Decimal(0)
        count=0
        first=last=None
        while current is not None and current[0]<stop:
            _,p,q,m=current
            first=p if first is None else first
            last=p
            if m:
                sell+=p*q
            else:
                buy+=p*q
            count+=1
            current=advance()
        history.append((buy,sell,count))
        b=sum(x[0] for x in history)
        s=sum(x[1] for x in history)
        yield {"available_at_ms":stop,"aggregate_trade_count":count,
               "first_print":str(first) if first is not None else None,
               "last_print":str(last) if last is not None else None,
               "quote_volume":str(buy+sell),"buy_quote_volume":str(buy),
               "sell_quote_volume":str(sell),
               "feature_refresh":stop%60000==0 and len(history)==12,
               "trailing_60s_imbalance":str((b-s)/(b+s)) if len(history)==12 and b+s else None,
               "coverage_verified":False,"executable_quote_verified":False}
