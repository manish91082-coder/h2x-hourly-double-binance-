"""Offline manifest validation; does not initiate acquisition."""
import re

def validate(windows):
    ordered=sorted(windows,key=lambda w:w["start_ms"])
    previous_end=None
    ids=set()
    for w in ordered:
        start,end=w["start_ms"],w["end_ms"]
        if type(start) is not int or type(end) is not int or start%3600000 or end-start!=3600000:
            raise ValueError("invalid hourly window")
        if previous_end is not None and start<previous_end:
            raise ValueError("overlapping window")
        if w["artifact_id"] in ids:
            raise ValueError("duplicate artifact")
        if not re.fullmatch(r"[0-9a-f]{64}",w["sha256"]):
            raise ValueError("invalid digest")
        ids.add(w["artifact_id"])
        previous_end=end
    return ordered
