"""Exploratory nonlinear print-return benchmark, not a trading signal."""
import math
import numpy as np
from H2X_HOURLY_DOUBLE.multivariate_baseline import FEATURES

def benchmark(train,test,horizon=60):
    if not train or not test or max(r["outcome"]["label_available_at_ms"] for r in train)>=min(r["feature_time_ms"] for r in test):
        raise ValueError("empty partition or chronological leakage")
    def arrays(rows):
        xs,ys=[],[]
        for r in rows:
            o=r["outcome"]
            y=o.get("print_return")
            if o["horizon_seconds"]!=horizon or y is None or not math.isfinite(y):
                continue
            x=[r["features"].get(k) for k in FEATURES]
            if x[3] is None or not math.isfinite(x[3]):
                continue
            xs.append([v if v is not None and math.isfinite(v) else np.nan for v in x])
            ys.append(y)
        return np.asarray(xs),np.asarray(ys)
    a,y=arrays(train)
    b,z=arrays(test)
    if len(y)<20 or not len(z):
        raise ValueError("insufficient observations")
    med=np.array([np.median(c[np.isfinite(c)]) if np.isfinite(c).any() else 0. for c in a.T])
    def fill(x):
        return np.column_stack((np.where(np.isfinite(x),x,med),~np.isfinite(x)))
    a,b=fill(a),fill(b)
    mean=a.mean(axis=0)
    scale=a.std(axis=0)
    scale[scale==0]=1
    a,b=np.clip((a-mean)/scale,-8,8),np.clip((b-mean)/scale,-8,8)
    i,j=np.triu_indices(len(FEATURES))
    def expand(x):
        return np.column_stack((x,x[:,i]*x[:,j]))
    a,b=expand(a),expand(b)
    mean=a.mean(axis=0)
    scale=a.std(axis=0)
    scale[scale==0]=1
    a,b=(a-mean)/scale,(b-mean)/scale
    predictions={"zero":np.zeros(len(z))}
    for alpha in (1.,100.,1000.):
        beta=np.linalg.solve(a.T@a+alpha*np.eye(a.shape[1]),a.T@(y-y.mean()))
        predictions[f"quadratic_{alpha}"]=b@beta+y.mean()
    return {"horizon_seconds":horizon,"train_valid":len(y),"test_valid":len(z),"expanded_features":a.shape[1],"executable_return_verified":False,"models":{k:{"mae":float(np.mean(abs(v-z))),"mse":float(np.mean((v-z)**2))} for k,v in predictions.items()}}
