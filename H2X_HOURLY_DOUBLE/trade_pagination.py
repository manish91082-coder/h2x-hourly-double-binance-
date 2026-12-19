"""Bounded offline collection; API completeness is not independently proven."""
def collect(fetch,start,end,max_pages=120,limit=1000):
    if end<=start or max_pages<1 or not 1<=limit<=1000:
        raise ValueError("invalid bounds")
    rows=[]
    cursor=None
    for page in range(max_pages):
        batch=fetch({"startTime":start,"endTime":end-1,"limit":limit} if cursor is None else {"fromId":cursor,"limit":limit})
        if not isinstance(batch,list) or len(batch)>limit:
            raise ValueError("invalid response")
        for row in batch:
            t,a=int(row["T"]),int(row["a"])
            if cursor is not None and a!=cursor:
                raise ValueError("sequence gap")
            if t<start or (rows and t<int(rows[-1]["T"])):
                raise ValueError("timestamp violation")
            if t>=end:
                return rows,{"pages":page+1,"termination":"right_boundary_observed","coverage_verified":False}
            rows.append(row)
            cursor=a+1
        if len(batch)<limit:
            return rows,{"pages":page+1,"termination":"short_page","coverage_verified":False}
    raise ValueError("page budget exhausted")
