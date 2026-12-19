"""Descriptive research only; no trading signals."""
from math import isfinite
from statistics import median

def describe(panel):
    for row in panel:
        t=row["available_at_ms"]
        assets=row["assets"]
        if not assets:
            raise ValueError("empty universe")
        values={}
        for s,f in assets.items():
            if f["available_at_ms"]!=t:
                raise ValueError("timestamp mismatch")
            v=f.get("return_60s")
            if v is not None and isfinite(v):
                values[s]=v
        m=median(values.values()) if values else None
        yield {"available_at_ms":t,"coverage":len(values)/len(assets),
               "median_return":m,"positive_fraction":sum(v>0 for v in values.values())/len(values) if values else None,
               "relative_returns":{s:v-m for s,v in values.items()},
               "predictive_validated":False}
