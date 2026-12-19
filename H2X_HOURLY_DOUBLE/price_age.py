"""Offline price continuity diagnostics; bin age is a lower bound, not exact trade age."""
from math import isfinite

def annotate(rows,max_bin_age_ms=15000):
    if max_bin_age_ms<0:
        raise ValueError("negative age limit")
    last_t=last_p=previous=None
    for row in rows:
        t=int(row["available_at_ms"])
        if previous is not None and t!=previous+5000:
            raise ValueError("noncontiguous bins")
        previous=t
        p=row["last_print"]
        if p is not None:
            p=float(p)
            if not isfinite(p) or p<=0:
                raise ValueError("invalid print")
            last_t,last_p=t,p
        age=None if last_t is None else t-last_t
        yield {"available_at_ms":t,"observed_print":p,"last_observed_bin_ms":last_t,
               "bin_age_ms":age,"age_upper_bound_ms":None if age is None else age+5000,
               "bounded_print":last_p if age is not None and age+5000<=max_bin_age_ms else None,
               "executable_quote_verified":False}
