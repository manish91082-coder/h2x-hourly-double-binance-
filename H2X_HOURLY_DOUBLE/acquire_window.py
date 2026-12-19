"""Public market data collection only; no authenticated or order endpoints."""
import hashlib
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path
from H2X_HOURLY_DOUBLE.microstructure import reconstruct
from H2X_HOURLY_DOUBLE.trade_pagination import collect
from H2X_HOURLY_DOUBLE.trade_boundary_audit import audit
from H2X_HOURLY_DOUBLE.causal_micro_features import extract
from H2X_HOURLY_DOUBLE.cross_asset_panel import align

def acquire(start,end,symbols,destination,max_pages=120):
    if type(start) is not int or type(end) is not int or start<0 or start%3600000 or end-start!=3600000 or end>int(time.time()*1000)-60000:
        raise ValueError("invalid closed UTC hour")
    if len(symbols)!=28 or len(set(symbols))!=28 or any(not s.isascii() or not s.isalnum() or s!=s.upper() for s in symbols):
        raise ValueError("invalid universe")
    if type(max_pages) is not int or not 1<=max_pages<=600:
        raise ValueError("invalid page budget")
    p=Path(destination)
    p.mkdir(parents=True,exist_ok=False)
    summary={}
    series={}
    for symbol in symbols:
        requests=[]
        def fetch(params):
            url="https://data-api.binance.vision/api/v3/aggTrades?"+urllib.parse.urlencode(dict(symbol=symbol,**params))
            with urllib.request.urlopen(url,timeout=20) as response:
                raw=response.read()
            name=symbol+"-page-"+str(len(requests))+".json"
            (p/name).write_bytes(raw)
            requests.append({"source":url,"file":name,"sha256":hashlib.sha256(raw).hexdigest()})
            time.sleep(.25)
            return json.loads(raw)
        try:
            rows,meta=collect(fetch,start,end,max_pages=max_pages)
        except ValueError as exc:
            raise ValueError(f"{symbol} hour {start}: {exc}; requests={len(requests)}") from exc
        left=right=None
        if rows:
            if int(rows[0]["a"])>0:
                l=fetch({"fromId":int(rows[0]["a"])-1,"limit":1})
                left=l[0] if l else None
            rr=fetch({"fromId":int(rows[-1]["a"])+1,"limit":1})
            right=rr[0] if rr else None
        meta["boundary_audit"]=audit(rows,start,end,left,right)
        features=list(reconstruct(rows,start,end))
        causal=list(extract(features))
        if len(features)!=720 or len(causal)!=59:
            raise ValueError("unexpected feature dimensions")
        (p/(symbol+"-features.json")).write_text(json.dumps(features))
        (p/(symbol+"-causal.json")).write_text(json.dumps(causal))
        meta.update(start_ms=start,end_ms=end,count=len(rows),bins=len(features),causal_rows=len(causal),requests=requests)
        summary[symbol]=meta
        series[symbol]=causal
    panel=align(series,symbols,start,end)
    if len(panel)!=59:
        raise ValueError("unexpected panel dimensions")
    (p/"panel.json").write_text(json.dumps(panel))
    (p/"summary.json").write_text(json.dumps(summary,indent=2))
    files={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(p.iterdir())}
    manifest={"start_ms":start,"end_ms":end,"symbols":list(symbols),"files":files,"independent_source_coverage_verified":False}
    (p/"manifest.json").write_text(json.dumps(manifest,sort_keys=True))
    return manifest
