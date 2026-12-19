"""Audit adjacent API records, not independent exchange completeness."""
def audit(rows,start,end,left,right):
    if end<=start:
        raise ValueError("invalid interval")
    if not rows:
        return {"adjacent_boundaries_verified":False,"independent_coverage_verified":False}
    ids=[int(x["a"]) for x in rows]
    times=[int(x["T"]) for x in rows]
    internal=all(b==a+1 for a,b in zip(ids,ids[1:])) and all(a<=b for a,b in zip(times,times[1:])) and all(start<=t<end for t in times)
    l=left is not None and int(left["a"])==ids[0]-1 and int(left["T"])<start
    r=right is not None and int(right["a"])==ids[-1]+1 and int(right["T"])>=end
    return {"internal_sequence_verified":internal,"left_boundary_verified":l,"right_boundary_verified":r,"adjacent_boundaries_verified":internal and l and r,"independent_coverage_verified":False}
