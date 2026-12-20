"""Offline feature-first evaluation universe, with fixed hourly boundaries."""
from H2X_HOURLY_DOUBLE.dataset_join import join

def eligible(panel,outcomes,start_ms,end_ms):
    if start_ms%3600000 or end_ms-start_ms!=3600000:
        raise ValueError("invalid hour")
    panel = tuple(panel)
    indexed={(r["symbol"],r["feature_time_ms"],r["outcome"]["horizon_seconds"]):r for r in join(panel,outcomes)}
    seen=set()
    for row in panel:
        t=row["available_at_ms"]
        if not start_ms<t<=end_ms:
            raise ValueError("outside hour")
        for s,f in row["assets"].items():
            if (s,t) in seen or f["available_at_ms"]!=t:
                raise ValueError("invalid feature identity")
            seen.add((s,t))
            for h in (60,300):
                maturity=t+h*1000
                if maturity>end_ms:
                    continue
                key=(s,t,h)
                if key in indexed:
                    yield indexed[key]
                else:
                    yield {"symbol":s,"feature_time_ms":t,"features":dict(f),
                           "outcome":{"feature_time_ms":t,"horizon_seconds":h,
                                      "label_available_at_ms":maturity,"print_return":None,
                                      "executable_return_verified":False,"label_absent":True}}
