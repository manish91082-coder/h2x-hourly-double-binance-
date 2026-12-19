"""Offline diagnostic, not an exchange execution simulation."""
import argparse
import json
from pathlib import Path
from decimal import Decimal
from .capital_feasibility import FeasibilityConfig

def audit(report):
    cfg=FeasibilityConfig()
    rows=[]
    for t in report["transactions"]:
        if t["side"]!="BUY":
            continue
        equity=Decimal(str(t["cash_before"]))*Decimal(str(cfg.starting_equity_usdt))
        cap=equity*Decimal(str(cfg.max_position_fraction))
        rows.append({"symbol":t["symbol"],"minute":t["minute"],
                     "oracle_cash_usdt":str(equity),"policy_budget_usdt":str(cap),
                     "full_allocation_policy_violation":cfg.max_position_fraction<1,
                     "assumed_minimum_fits_before_costs":cap>=Decimal(str(cfg.exchange_minimum_notional_usdt)),
                     "historical_exchange_filters":"UNVERIFIED","liquidity":"UNVERIFIED"})
    return {"mode":"OFFLINE_POLICY_DIAGNOSTIC","buy_count":len(rows),
            "allocation_violations":sum(x["full_allocation_policy_violation"] for x in rows),
            "rows":rows,"historical_execution_verified":False,"live_orders":0}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--input",required=True)
    p.add_argument("--output",required=True)
    a=p.parse_args()
    result=audit(json.loads(Path(a.input).read_text()))
    Path(a.output).write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!="rows"}))
