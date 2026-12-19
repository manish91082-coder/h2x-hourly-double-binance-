"""Descriptive offline diagnostics; no trading signals."""
from math import isfinite
from statistics import median

def summarize(panel):
    previous=None
    for row in panel:
        t=int(row["available_at_ms"])
        if previous is not None and t!=previous+60000:
            raise ValueError("panel timestamp gap")
        previous=t
        assets=row["assets"]
        if not assets:
            raise ValueError("empty universe")
        valid={}
        for symbol, feature in assets.items():
            if int(feature["available_at_ms"])!=t:
                raise ValueError("feature timestamp mismatch")
            value=feature.get("return_60s")
            if value is not None and isfinite(value):
                valid[symbol]=value
        yield {"available_at_ms":t,"asset_count":len(assets),
               "valid_count":len(valid),"coverage_fraction":len(valid)/len(assets),
               "median_observed_return":median(valid.values()) if valid else None,
               "missing_symbols":sorted(set(assets)-set(valid)),
               "execution_verified":False}
