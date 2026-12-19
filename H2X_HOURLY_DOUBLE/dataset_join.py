"""Offline research only; outcomes are never included in feature dictionaries."""
def join(panel, outcomes):
    index={}
    for symbol, rows in outcomes.items():
        for y in rows:
            t=y["feature_time_ms"]
            h=y["horizon_seconds"]
            if h not in (60,300) or y["label_available_at_ms"]!=t+h*1000:
                raise ValueError("invalid maturity")
            k=(symbol,t,h)
            if k in index:
                raise ValueError("duplicate label")
            index[k]=y
    seen=set()
    for row in panel:
        t=row["available_at_ms"]
        for symbol,f in row["assets"].items():
            if f["available_at_ms"]!=t or (symbol,t) in seen:
                raise ValueError("invalid feature timestamp")
            seen.add((symbol,t))
            for h in (60,300):
                y=index.get((symbol,t,h))
                if y is not None:
                    yield {"symbol":symbol,"feature_time_ms":t,"features":dict(f),"outcome":dict(y)}

def partition(rows, validation_start, test_start):
    if validation_start>=test_start:
        raise ValueError("invalid boundaries")
    result={"train":[],"validation":[],"test":[],"purged":[]}
    for r in rows:
        t=r["feature_time_ms"]
        end=r["outcome"]["label_available_at_ms"]
        if end<=t:
            raise ValueError("invalid maturity")
        if t<validation_start:
            key="train" if end<validation_start else "purged"
        elif t<test_start:
            key="validation" if end<test_start else "purged"
        else:
            key="test"
        result[key].append(r)
    return result
