"""Plan closed UTC hours without overlapping existing research windows."""
from H2X_HOURLY_DOUBLE.window_registry import validate

HOUR=3600000

def plan(as_of_ms, existing, count=24, lag_ms=60000):
    if type(as_of_ms) is not int or type(count) is not int or not 1<=count<=24 or type(lag_ms) is not int or lag_ms<60000:
        raise ValueError("invalid acquisition planning parameters")
    existing=validate(existing,legacy=True)
    end=((as_of_ms-lag_ms)//HOUR)*HOUR
    if end<count*HOUR:
        raise ValueError("insufficient historical range")
    return [{"start_ms":s,"end_ms":s+HOUR} for s in range(end-count*HOUR,end,HOUR)
            if not any(s<w["end_ms"] and s+HOUR>w["start_ms"] for w in existing)]
