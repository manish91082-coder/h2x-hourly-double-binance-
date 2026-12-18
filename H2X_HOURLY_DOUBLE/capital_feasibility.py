#!/usr/bin/env python3
"""Auditable feasibility arithmetic for doubling capital within one 60-minute cycle."""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class FeasibilityConfig:
    starting_equity_usdt: float = 10.0
    hourly_target_multiple: float = 2.0
    max_risk_fraction_per_trade: float = 0.0025
    minimum_trade_duration_seconds: int = 60
    max_position_fraction: float = 0.50
    exchange_minimum_notional_usdt: float = 5.0
    fee_rate_per_side: float = 0.001
    full_round_trip_spread_bps: float = 2.0
    slippage_bps_per_side: float = 2.0
    cycle_duration_seconds: int = 3600


def _validate(config: FeasibilityConfig) -> None:
    numeric = (
        config.starting_equity_usdt,
        config.hourly_target_multiple,
        config.max_risk_fraction_per_trade,
        config.max_position_fraction,
        config.exchange_minimum_notional_usdt,
        config.fee_rate_per_side,
        config.full_round_trip_spread_bps,
        config.slippage_bps_per_side,
    )
    if not all(math.isfinite(float(value)) for value in numeric):
        raise ValueError("all feasibility inputs must be finite")
    if config.starting_equity_usdt <= 0 or config.hourly_target_multiple <= 1:
        raise ValueError("capital must be positive and target multiple > 1")
    if not 0 < config.max_risk_fraction_per_trade <= 0.01:
        raise ValueError("risk fraction must be >0 and <=1%")
    if not 0 < config.max_position_fraction <= 1:
        raise ValueError("max position fraction must be in (0,1]")
    if config.minimum_trade_duration_seconds <= 0 or config.cycle_duration_seconds <= 0:
        raise ValueError("durations must be positive")
    if config.exchange_minimum_notional_usdt <= 0:
        raise ValueError("minimum notional must be positive")
    if min(config.fee_rate_per_side, config.full_round_trip_spread_bps, config.slippage_bps_per_side) < 0:
        raise ValueError("cost assumptions cannot be negative")


def trades_needed_for_target(
    starting_equity_usdt: float,
    target_equity_usdt: float,
    risk_budget_per_trade_usdt: float,
    net_r_multiple_per_winning_trade: float,
) -> int:
    """Number of consecutive net wins required when each risk budget is fixed to cycle start."""
    values=(starting_equity_usdt,target_equity_usdt,risk_budget_per_trade_usdt,net_r_multiple_per_winning_trade)
    if not all(math.isfinite(float(value)) for value in values):
        raise ValueError("inputs must be finite")
    if starting_equity_usdt <= 0 or target_equity_usdt <= starting_equity_usdt:
        raise ValueError("target must exceed positive starting equity")
    if risk_budget_per_trade_usdt <= 0 or net_r_multiple_per_winning_trade <= 0:
        raise ValueError("risk budget and net R must be positive")
    net_profit = risk_budget_per_trade_usdt * net_r_multiple_per_winning_trade
    return math.ceil((target_equity_usdt-starting_equity_usdt)/net_profit)


def trades_needed_with_compounding(
    starting_equity_usdt: float,
    target_equity_usdt: float,
    risk_fraction_of_current_equity: float,
    net_r_multiple_per_winning_trade: float,
) -> int:
    """Consecutive winning trades when each trade risks a fixed fraction of then-current equity."""
    values=(starting_equity_usdt,target_equity_usdt,risk_fraction_of_current_equity,net_r_multiple_per_winning_trade)
    if not all(math.isfinite(float(value)) for value in values):
        raise ValueError("inputs must be finite")
    if starting_equity_usdt<=0 or target_equity_usdt<=starting_equity_usdt:
        raise ValueError("target must exceed positive starting equity")
    if not 0<risk_fraction_of_current_equity<1 or net_r_multiple_per_winning_trade<=0:
        raise ValueError("risk fraction must be in (0,1) and net R positive")
    per_trade_growth=risk_fraction_of_current_equity*net_r_multiple_per_winning_trade
    if per_trade_growth<=-1:
        raise ValueError("per-trade growth must exceed -100%")
    return math.ceil(math.log(target_equity_usdt/starting_equity_usdt)/math.log1p(per_trade_growth))


def minimum_gross_price_gain_pct(
    target_profit_usdt: float,
    position_notional_usdt: float,
    *,
    fee_rate_per_side: float,
    full_round_trip_spread_bps: float,
    slippage_bps_per_side: float,
) -> float:
    """Gross long price gain required for target profit after simple round-trip costs."""
    values=(target_profit_usdt,position_notional_usdt,fee_rate_per_side,full_round_trip_spread_bps,slippage_bps_per_side)
    if not all(math.isfinite(float(value)) for value in values):
        raise ValueError("inputs must be finite")
    if target_profit_usdt <= 0 or position_notional_usdt <= 0:
        raise ValueError("profit and notional must be positive")
    if min(fee_rate_per_side,full_round_trip_spread_bps,slippage_bps_per_side)<0:
        raise ValueError("cost inputs cannot be negative")
    round_trip_cost_fraction = (
        2.0*fee_rate_per_side
        + (full_round_trip_spread_bps+2.0*slippage_bps_per_side)/10_000.0
    )
    return ((target_profit_usdt/position_notional_usdt)+round_trip_cost_fraction)*100.0


def assess_feasibility(config: FeasibilityConfig = FeasibilityConfig()) -> dict[str, Any]:
    _validate(config)
    start=config.starting_equity_usdt
    target=start*config.hourly_target_multiple
    risk_budget=start*config.max_risk_fraction_per_trade
    theoretical_max_trades=config.cycle_duration_seconds//config.minimum_trade_duration_seconds
    max_notional=start*config.max_position_fraction
    min_notional=config.exchange_minimum_notional_usdt
    min_order_fits=max_notional+1e-12>=min_notional

    requested_r_multiples=(1.0,2.0,3.0,5.0,6.6666666667,10.0,20.0)
    scenarios=[]
    for r in requested_r_multiples:
        fixed_count=trades_needed_for_target(start,target,risk_budget,r)
        compounded_count=trades_needed_with_compounding(
            start,target,config.max_risk_fraction_per_trade,r
        )
        scenarios.append({
            "net_r_multiple_per_winning_trade":r,
            "net_profit_on_first_winning_trade_usdt":round(risk_budget*r,8),
            "fixed_cycle_start_risk_consecutive_wins_required":fixed_count,
            "fixed_risk_minimum_seconds_per_trade_to_fit_cycle":round(config.cycle_duration_seconds/fixed_count,4),
            "fixed_risk_fits_one_minute_minimum_trade_duration":fixed_count<=theoretical_max_trades,
            "current_equity_compounding_consecutive_wins_required":compounded_count,
            "compounding_minimum_seconds_per_trade_to_fit_cycle":round(config.cycle_duration_seconds/compounded_count,4),
            "compounding_fits_one_minute_minimum_trade_duration":compounded_count<=theoretical_max_trades,
            "assumes_no_losses":True,
            "assumes_every_trade_uses_the_full_risk_fraction":True
        })

    net_r_needed_at_max_trade_count=(config.hourly_target_multiple**(1/theoretical_max_trades)-1)/config.max_risk_fraction_per_trade if theoretical_max_trades else None
    gross_move = minimum_gross_price_gain_pct(
        target-start,
        max_notional,
        fee_rate_per_side=config.fee_rate_per_side,
        full_round_trip_spread_bps=config.full_round_trip_spread_bps,
        slippage_bps_per_side=config.slippage_bps_per_side,
    ) if max_notional>0 else None

    return {
        "schema_version":"1.0",
        "objective":"Net realized equity >=2x cycle-start equity within 3600 seconds",
        "config":asdict(config),
        "target_equity_usdt":round(target,8),
        "profit_gap_usdt":round(target-start,8),
        "first_trade_risk_budget_usdt":round(risk_budget,8),
        "risk_budget_mode":"FIXED_PERCENTAGE_OF_CURRENT_RECONCILED_EQUITY_WITHIN_CYCLE",
        "max_position_notional_usdt":round(max_notional,8),
        "exchange_minimum_notional_usdt":min_notional,
        "minimum_notional_fits_max_position_cap":min_order_fits,
        "round_trip_fee_spread_slippage_assumptions":{
            "fee_rate_per_side":config.fee_rate_per_side,
            "full_round_trip_spread_bps":config.full_round_trip_spread_bps,
            "slippage_bps_per_side":config.slippage_bps_per_side
        },
        "max_theoretical_sequential_trades_per_cycle":theoretical_max_trades,
        "minimum_average_net_r_multiple_needed_at_max_trade_count_with_compounding":round(net_r_needed_at_max_trade_count,6) if net_r_needed_at_max_trade_count is not None else None,
        "gross_underlying_price_gain_pct_needed_if_max_position_were_held_for_whole_target":round(gross_move,6) if gross_move is not None else None,
        "trade_count_scenarios":scenarios,
        "interpretation":"Upper-bound arithmetic only. Assumes consecutive winners, full risk budget use on every trade, no market gaps, no failed fills and minimum holding time only. Real outcomes will be worse. It does not prove impossibility in every possible market regime, nor establish a tradable strategy.",
        "live_trading_enabled":False,
        "orders_placed":0
    }


def main()->int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",default="H2X_HOURLY_DOUBLE/data/research/capital_feasibility.json")
    args=parser.parse_args()
    result=assess_feasibility()
    from pathlib import Path
    target=Path(args.output)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(json.dumps({k:result[k] for k in (
        "target_equity_usdt",
        "first_trade_risk_budget_usdt",
        "max_theoretical_sequential_trades_per_cycle",
        "minimum_average_net_r_multiple_needed_at_max_trade_count_with_compounding",
        "gross_underlying_price_gain_pct_needed_if_max_position_were_held_for_whole_target",
        "minimum_notional_fits_max_position_cap",
        "trade_count_scenarios",
    )},indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
