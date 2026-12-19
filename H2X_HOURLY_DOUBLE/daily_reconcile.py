"""Offline artifact integrity and exact daily coverage audit."""
import hashlib
import json
from pathlib import Path

def reconcile(root, end_ms):
    manifests={}
    universe=None
    for path in Path(root).rglob("manifest.json"):
        m=json.loads(path.read_text())
        start,end=m["start_ms"],m["end_ms"]
        if start in manifests or start%3600000 or end-start!=3600000:
            raise ValueError("duplicate or invalid hour")
        symbols=set(m["symbols"])
        if len(symbols)!=28 or len(m["symbols"])!=28:
            raise ValueError("invalid universe")
        if universe is None:
            universe=symbols
        if universe!=symbols:
            raise ValueError("universe mismatch")
        files=m["files"]
        required={"panel.json","summary.json"}|{s+suffix for s in symbols for suffix in ("-features.json","-causal.json")}
        if not required.issubset(files):
            raise ValueError("missing required files")
        for name,digest in files.items():
            if Path(name).name!=name:
                raise ValueError("invalid file path")
            if hashlib.sha256((path.parent/name).read_bytes()).hexdigest()!=digest:
                raise ValueError("digest mismatch")
        panel=json.loads((path.parent/"panel.json").read_text())
        if len(panel)!=59 or any(set(row["assets"])!=symbols or row["available_at_ms"]!=start+(i+1)*60000 for i,row in enumerate(panel)):
            raise ValueError("panel coverage mismatch")
        manifests[start]=path
    expected=set(range(end_ms-24*3600000,end_ms,3600000))
    if set(manifests)!=expected:
        raise ValueError(f"daily coverage mismatch: missing={sorted(expected-set(manifests))}, extra={sorted(set(manifests)-expected)}")
    return {"hours":24,"assets":28,"panel_timestamps":24*59,"start_ms":min(expected),"end_ms":end_ms,"artifact_integrity_verified":True,"independent_source_coverage_verified":False}
