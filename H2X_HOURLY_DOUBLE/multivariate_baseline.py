"""Offline multivariate print-return benchmark; no execution claims."""
import math
import numpy as np

FEATURES=("return_5s","return_15s","return_30s","return_60s","realized_volatility_60s","quote_volume_60s","imbalance_60s","aggregate_count_60s","nonempty_bins_60s")

CROSS_FEATURES=FEATURES+('market_coverage','market_median_return_60s','relative_return_60s','relative_rank_60s')

def benchmark(train,test,horizon=60,features=FEATURES):
    if not train or not test or max(r["outcome"]["label_available_at_ms"] for r in train)>=min(r["feature_time_ms"] for r in test):
        raise ValueError("empty partition or chronological leakage")
    def arrays(rows):
        xs,ys=[],[]
        for r in rows:
            y=r["outcome"]
            z=y.get("print_return")
            if y["horizon_seconds"]!=horizon or z is None or not math.isfinite(z):
                continue
            f=r["features"]
            x=[f.get(k) for k in features]
            if x[3] is None or not math.isfinite(x[3]):
                continue
            xs.append([float(v) if v is not None and math.isfinite(v) else np.nan for v in x])
            ys.append(z)
        return np.asarray(xs),np.asarray(ys)
    a,y=arrays(train)
    b,z=arrays(test)
    if len(y)<20 or not len(z):
        raise ValueError("insufficient observations")
    med=np.array([np.median(col[np.isfinite(col)]) if np.isfinite(col).any() else 0. for col in a.T])
    def fill(x):
        return np.column_stack((np.where(np.isfinite(x),x,med),~np.isfinite(x)))
    a,b=fill(a),fill(b)
    mean=a.mean(axis=0)
    scale=a.std(axis=0)
    scale[scale==0]=1
    a,b=(a-mean)/scale,(b-mean)/scale
    predictions={"zero":np.zeros(len(z)),"train_mean":np.full(len(z),y.mean())}
    for alpha in (0.01,1.,100.):
        beta=np.linalg.solve(a.T@a+alpha*np.eye(a.shape[1]),a.T@(y-y.mean()))
        predictions[f"ridge_{alpha}"]=b@beta+y.mean()
    return {"horizon_seconds":horizon,"train_valid":len(y),"test_valid":len(z),"features":list(features),"executable_return_verified":False,"models":{k:{"mae":float(np.mean(abs(v-z))),"mse":float(np.mean((v-z)**2))} for k,v in predictions.items()}}
