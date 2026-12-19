"""Offline evidence parser. Current snapshots never establish historical rules."""
from decimal import Decimal, InvalidOperation
from datetime import datetime

def parse_snapshot(payload, observed_at, symbols):
    stamp=datetime.fromisoformat(observed_at.replace("Z","+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("timezone required")
    records={}
    for row in payload["symbols"]:
        symbol=row["symbol"]
        if symbol not in symbols:
            continue
        if symbol in records:
            raise ValueError("duplicate symbol")
        filters={f["filterType"]:f for f in row["filters"]}
        lot=filters.get("LOT_SIZE",{})
        notionals=[filters[k] for k in ("MIN_NOTIONAL","NOTIONAL") if k in filters]
        try:
            step=Decimal(lot["stepSize"])
            minimum=Decimal(lot["minQty"])
            maximum=Decimal(lot["maxQty"])
            values=[Decimal(f["minNotional"]) for f in notionals]
            valid=bool(values) and all(v.is_finite() and v>0 for v in [step,minimum,maximum,*values]) and maximum>=minimum
        except (KeyError,InvalidOperation,TypeError):
            valid=False
        records[symbol]={"observed_at":observed_at,"status":row.get("status"),
            "filters":filters,"limit_order_filter_fields_present":valid,
            "historical_applicability":"UNVERIFIED","execution_verified":False}
    return {"mode":"CURRENT_SNAPSHOT_ONLY","records":records,
            "missing_symbols":sorted(set(symbols)-set(records)),
            "historical_applicability":"UNVERIFIED","live_orders":0}
