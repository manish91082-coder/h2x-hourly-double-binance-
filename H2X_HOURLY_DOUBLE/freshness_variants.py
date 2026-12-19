"""Offline comparative feature variants; strict labels remain unchanged."""
from H2X_HOURLY_DOUBLE.price_age import annotate

def variants(bins, timestamps, caps=(5000,10000,15000,30000)):
    bins=list(bins)
    timestamps=list(timestamps)
    for cap in caps:
        indexed={r["available_at_ms"]:r for r in annotate(bins,cap)}
        rows=[]
        for t in timestamps:
            a=indexed.get(t)
            b=indexed.get(t-60000)
            p=a["bounded_print"] if a else None
            q=b["bounded_print"] if b else None
            rows.append({"available_at_ms":t,"return_60s":p/q-1 if p is not None and q is not None else None,
                         "current_age_upper_bound_ms":a["age_upper_bound_ms"] if a else None,
                         "lag_age_upper_bound_ms":b["age_upper_bound_ms"] if b else None,
                         "freshness_cap_ms":cap,"executable_quote_verified":False})
        yield cap,rows
