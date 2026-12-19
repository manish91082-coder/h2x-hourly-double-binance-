"""Contemporaneous cross-sectional features; no outcome access."""
from math import isfinite
from statistics import median

def enrich(panel,min_coverage=0.8):
    if not 0<min_coverage<=1:
        raise ValueError("invalid coverage")
    for row in panel:
        t=row["available_at_ms"]
        assets=row["assets"]
        if not assets or any(f["available_at_ms"]!=t for f in assets.values()):
            raise ValueError("invalid panel timestamp")
        valid={s:f["return_60s"] for s,f in assets.items() if f.get("return_60s") is not None and isfinite(f["return_60s"])}
        coverage=len(valid)/len(assets)
        sufficient=coverage>=min_coverage
        center=median(valid.values()) if sufficient else None
        yield {"available_at_ms":t,"assets":{s:{**f,"market_coverage":coverage,"market_median_return_60s":center,"relative_return_60s":valid[s]-center if sufficient and s in valid else None,"relative_rank_60s":(sum(v<valid[s] for v in valid.values())+0.5*sum(v==valid[s] for v in valid.values()))/len(valid) if sufficient and s in valid else None} for s,f in assets.items()}}
