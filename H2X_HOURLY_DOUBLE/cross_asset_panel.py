"""Timestamp-aligned research panel; missing observations remain explicit."""
from math import isfinite

def align(series, expected_symbols, start_ms, end_ms):
    symbols=sorted(set(expected_symbols))
    if not symbols or set(series)!=set(symbols) or start_ms%60000 or end_ms%60000 or end_ms<=start_ms:
        raise ValueError("invalid universe or window")
    times=list(range(start_ms+120000,end_ms+1,60000))
    indexed={}
    for symbol in symbols:
        rows=series[symbol]
        if [int(r["available_at_ms"]) for r in rows]!=times:
            raise ValueError("timestamp coverage mismatch: "+symbol)
        indexed[symbol]={int(r["available_at_ms"]):r for r in rows}
    panel=[]
    for t in times:
        values={s:indexed[s][t] for s in symbols}
        valid={s:r["return_60s"] for s,r in values.items() if r.get("return_60s") is not None and isfinite(r["return_60s"])}
        panel.append({"available_at_ms":t,"assets":values,"valid_return_count":len(valid),"missing_return_symbols":sorted(set(symbols)-set(valid)),"execution_verified":False})
    return panel
