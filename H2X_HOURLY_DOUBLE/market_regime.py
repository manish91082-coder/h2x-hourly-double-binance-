"""Descriptive contemporaneous regimes, not forecasts or trading signals."""
from math import isfinite
from statistics import median

def classify(row, min_coverage=.8, threshold=.001):
    if not 0<min_coverage<=1 or not isfinite(threshold) or threshold<=0:
        raise ValueError("invalid diagnostic thresholds")
    t=int(row["available_at_ms"])
    assets=row["assets"]
    if not assets:
        raise ValueError("empty universe")
    values={}
    for symbol,f in assets.items():
        if int(f["available_at_ms"])!=t:
            raise ValueError("timestamp mismatch")
        v=f.get("return_60s")
        if v is not None and isfinite(v):
            values[symbol]=v
    coverage=len(values)/len(assets)
    center=median(values.values()) if values else None
    regime="INSUFFICIENT_COVERAGE"
    if coverage>=min_coverage:
        regime="UPWARD" if center>=threshold else "DOWNWARD" if center<=-threshold else "NEUTRAL"
    return {"available_at_ms":t,"regime":regime,"coverage":coverage,
            "median_return":center,"relative_returns":{s:v-center for s,v in values.items()},
            "predictive_validated":False,"execution_verified":False}
