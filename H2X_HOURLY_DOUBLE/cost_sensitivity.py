"""Research-only cost accounting, not an executable fill model."""
from math import isfinite

def factor(print_return,fee_bps,spread_bps,slippage_bps):
    values=(print_return,fee_bps,spread_bps,slippage_bps)
    if not all(isfinite(v) for v in values) or print_return < -1 or any(not 0<=v<10000 for v in values[1:]):
        raise ValueError("invalid return or costs")
    return (1+print_return)*(1-fee_bps/10000)**2*(1-spread_bps/10000)*(1-slippage_bps/10000)

def simulate(trades,initial=10.,fee_bps=10.,spread_bps=5.,slippage_bps=5.):
    if not isfinite(initial) or initial<=0:
        raise ValueError("invalid initial capital")
    capital=peak=initial
    drawdown=0.
    previous=None
    count=0
    for t in trades:
        entry,exit=t["entry_ms"],t["exit_ms"]
        if exit<=entry or (previous is not None and entry<previous):
            raise ValueError("overlapping or invalid trade interval")
        capital*=factor(t["print_return"],fee_bps,spread_bps,slippage_bps)
        if not isfinite(capital):
            raise ValueError("capital overflow")
        peak=max(peak,capital)
        drawdown=max(drawdown,1-capital/peak)
        previous=exit
        count+=1
    return {"initial_capital":initial,"ending_capital":capital,"net_return":capital/initial-1,"max_drawdown":drawdown,"trades":count,"no_trade_capital":initial,"executable_return_verified":False,"costs_assumed":True}
