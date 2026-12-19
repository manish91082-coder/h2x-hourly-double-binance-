"""Research reporting only; no trading signals or order execution."""
import math
import statistics

INITIAL=10.0
TARGET=INITIAL*2**24
LEVELS={"oracle","in_sample","held_out","forward_paper","realized"}

def evaluate(records):
    groups={}
    seen=set()
    for r in records:
        level=r["evidence"]
        if level not in LEVELS:
            raise ValueError("unknown evidence")
        start,end=r["start_ms"],r["end_ms"]
        if type(start) is not int or type(end) is not int or start<0 or end-start!=86400000:
            raise ValueError("expected exact 24-hour window")
        if r["initial_capital"]!=INITIAL:
            raise ValueError("inconsistent initial capital")
        c=r["net_ending_capital"]
        if not math.isfinite(c) or c<0:
            raise ValueError("invalid capital")
        key=(r["strategy"],level)
        identity=(key,start,end)
        if identity in seen:
            raise ValueError("duplicate evaluation")
        seen.add(identity)
        groups.setdefault(key,[]).append((start,end,c))
    result=[]
    for (strategy,level),rows in sorted(groups.items()):
        rows.sort()
        values=sorted(r[2] for r in rows)
        n=len(values)
        best=values[-1]
        result.append(dict(strategy=strategy,evidence=level,sample_count=n,
            best_observed_net_capital=best,median_net_capital=statistics.median(values),
            worst_net_capital=values[0],lower_10pct_net_capital=values[math.floor(.1*(n-1))],
            best_return_pct=(best/INITIAL-1)*100,target_capital=TARGET,
            target_gap=TARGET-best,target_hits=sum(c>=TARGET for c in values),
            target_hit_rate=sum(c>=TARGET for c in values)/n,
            overlapping_windows=any(a[1]>b[0] for a,b in zip(rows,rows[1:])),
            universal_maximum_verified=False))
    return result
