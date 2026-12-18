#!/usr/bin/env python3
"""Deterministic one-hour paper-capital cycle accounting. No exchange-order code."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

INITIAL_CAPITAL_USDT = 10.0
HOURLY_MULTIPLIER = 2.0
CYCLE_SECONDS = 3600
DEFAULT_MAX_RISK_FRACTION = 0.0025
DEFAULT_MAX_POSITION_FRACTION = 0.50


def parse_utc(value: str | datetime) -> datetime:
    parsed = value if isinstance(value, datetime) else datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must include an explicit timezone")
    return parsed.astimezone(timezone.utc)


def required_underlying_move_pct(
    starting_equity_usdt: float,
    position_notional_usdt: float,
    *,
    fee_rate_per_side: float = 0.001,
    spread_bps_full_round_trip: float = 0.0,
    slippage_bps_per_side: float = 0.0,
) -> float:
    """Gross long-price rise needed to net +100% of starting equity after costs.

    Fees and per-side execution friction are charged on entry and exit notional.
    Spread is supplied as the full round-trip spread in basis points.
    """
    values = (starting_equity_usdt, position_notional_usdt, fee_rate_per_side,
              spread_bps_full_round_trip, slippage_bps_per_side)
    if not all(math.isfinite(float(x)) for x in values):
        raise ValueError("all inputs must be finite")
    if starting_equity_usdt <= 0 or position_notional_usdt <= 0:
        raise ValueError("equity and position notional must be positive")
    if fee_rate_per_side < 0 or spread_bps_full_round_trip < 0 or slippage_bps_per_side < 0:
        raise ValueError("cost inputs cannot be negative")
    per_side_cost = fee_rate_per_side + (
        spread_bps_full_round_trip / 2.0 + slippage_bps_per_side
    ) / 10_000.0
    if per_side_cost >= 1:
        raise ValueError("execution costs are not feasible")
    gross_return = (starting_equity_usdt / position_notional_usdt + 2.0 * per_side_cost) / (1.0 - per_side_cost)
    return gross_return * 100.0


def trades_required_to_compound(
    net_return_per_trade_fraction: float,
    multiplier: float = HOURLY_MULTIPLIER,
) -> int:
    """Number of equal net winning sequential trades needed when profits compound."""
    if not math.isfinite(net_return_per_trade_fraction) or net_return_per_trade_fraction <= 0:
        raise ValueError("net_return_per_trade_fraction must be positive and finite")
    if not math.isfinite(multiplier) or multiplier <= 1:
        raise ValueError("multiplier must be greater than one")
    return math.ceil(math.log(multiplier) / math.log1p(net_return_per_trade_fraction))


def compounded_equity(
    starting_equity_usdt: float,
    net_return_per_trade_fraction: float,
    trades: int,
) -> float:
    if starting_equity_usdt <= 0 or trades < 0:
        raise ValueError("starting equity must be positive and trades non-negative")
    if net_return_per_trade_fraction <= -1 or not math.isfinite(net_return_per_trade_fraction):
        raise ValueError("net return must be finite and greater than -100%")
    return starting_equity_usdt * (1.0 + net_return_per_trade_fraction) ** trades


@dataclass
class IntrahourCycle:
    """One actual 60-minute capital window; permits multiple sequential paper trades."""

    cycle_id: str
    start_time_utc: str
    starting_equity_usdt: float = INITIAL_CAPITAL_USDT
    multiplier: float = HOURLY_MULTIPLIER
    duration_seconds: int = CYCLE_SECONDS
    max_risk_fraction: float = DEFAULT_MAX_RISK_FRACTION
    max_position_fraction: float = DEFAULT_MAX_POSITION_FRACTION
    strategy_active: bool = False
    trades: list[dict[str, Any]] = field(default_factory=list)
    realized_net_pnl_usdt: float = 0.0
    last_exit_time_utc: str | None = None

    def __post_init__(self) -> None:
        self.start_time = parse_utc(self.start_time_utc)
        self.start_time_utc = self.start_time.isoformat()
        if not self.cycle_id.strip():
            raise ValueError("cycle_id cannot be empty")
        if self.starting_equity_usdt <= 0:
            raise ValueError("starting_equity_usdt must be positive")
        if self.multiplier <= 1:
            raise ValueError("multiplier must be greater than one")
        if self.duration_seconds <= 0:
            raise ValueError("duration_seconds must be positive")
        if not 0 < self.max_risk_fraction <= 0.01:
            raise ValueError("max_risk_fraction must be > 0 and <= 1%")
        if not 0 < self.max_position_fraction <= 1:
            raise ValueError("max_position_fraction must be > 0 and <= 100%")

    @property
    def end_time(self) -> datetime:
        return self.start_time + timedelta(seconds=self.duration_seconds)

    @property
    def target_equity_usdt(self) -> float:
        return self.starting_equity_usdt * self.multiplier

    @property
    def current_equity_usdt(self) -> float:
        return self.starting_equity_usdt + self.realized_net_pnl_usdt

    @property
    def remaining_gap_usdt(self) -> float:
        return max(0.0, self.target_equity_usdt - self.current_equity_usdt)

    def activate_paper_strategy(self) -> None:
        """Mark that an actual tested paper strategy was active in this cycle."""
        self.strategy_active = True

    def record_closed_long_trade(
        self,
        *,
        trade_id: str,
        symbol: str,
        entry_time_utc: str,
        exit_time_utc: str,
        entry_price: float,
        exit_price: float,
        quantity: float,
        planned_stop_price: float,
        entry_fee_usdt: float,
        exit_fee_usdt: float,
        slippage_usdt: float = 0.0,
        minimum_notional_usdt: float = 5.0,
    ) -> dict[str, Any]:
        """Record a closed Spot-long paper trade; simultaneous positions are prohibited."""
        if not trade_id or any(x["trade_id"] == trade_id for x in self.trades):
            raise ValueError("trade_id must be non-empty and unique")
        if not symbol or not symbol.endswith("USDT"):
            raise ValueError("only explicit USDT-quoted Spot symbols are accepted")
        entry_time = parse_utc(entry_time_utc)
        exit_time = parse_utc(exit_time_utc)
        if not self.start_time <= entry_time < exit_time <= self.end_time:
            raise ValueError("trade entry/exit must be inside this 60-minute cycle")
        if self.last_exit_time_utc is not None and entry_time < parse_utc(self.last_exit_time_utc):
            raise ValueError("overlapping or out-of-order positions are prohibited")

        numeric = (entry_price, exit_price, quantity, planned_stop_price,
                   entry_fee_usdt, exit_fee_usdt, slippage_usdt, minimum_notional_usdt)
        if not all(math.isfinite(float(x)) for x in numeric):
            raise ValueError("trade inputs must be finite")
        if min(entry_price, exit_price, quantity, minimum_notional_usdt) <= 0:
            raise ValueError("prices, quantity and minimum notional must be positive")
        if min(entry_fee_usdt, exit_fee_usdt, slippage_usdt) < 0:
            raise ValueError("fees and slippage cannot be negative")
        if not 0 < planned_stop_price < entry_price:
            raise ValueError("Spot-long planned stop must be below entry price")

        entry_notional = entry_price * quantity
        if entry_notional + 1e-10 < minimum_notional_usdt:
            raise ValueError("entry notional is below the symbol minimum")
        position_cap = self.current_equity_usdt * self.max_position_fraction
        if entry_notional > position_cap + 1e-10:
            raise ValueError("position exceeds the configured equity fraction")

        planned_risk = (
            (entry_price - planned_stop_price) * quantity
            + entry_fee_usdt + exit_fee_usdt + slippage_usdt
        )
        # Keep the risk percentage fixed, but compound the USDT budget with
        # currently reconciled equity inside this 60-minute cycle.
        risk_cap = self.current_equity_usdt * self.max_risk_fraction
        if planned_risk > risk_cap + 1e-10:
            raise ValueError("planned trade loss including costs exceeds the cycle risk budget")
        if self.current_equity_usdt >= self.target_equity_usdt:
            raise ValueError("cycle target already reached; no further entry is allowed")

        gross_pnl = (exit_price - entry_price) * quantity
        total_costs = entry_fee_usdt + exit_fee_usdt + slippage_usdt
        net_pnl = gross_pnl - total_costs
        trade = {
            "trade_id": trade_id,
            "symbol": symbol,
            "side": "LONG",
            "entry_time_utc": entry_time.isoformat(),
            "exit_time_utc": exit_time.isoformat(),
            "entry_price": entry_price,
            "exit_price": exit_price,
            "quantity": quantity,
            "entry_notional_usdt": entry_notional,
            "gross_pnl_usdt": gross_pnl,
            "entry_fee_usdt": entry_fee_usdt,
            "exit_fee_usdt": exit_fee_usdt,
            "slippage_usdt": slippage_usdt,
            "total_costs_usdt": total_costs,
            "net_realized_pnl_usdt": net_pnl,
            "planned_risk_usdt": planned_risk,
            "risk_cap_limit_usdt": risk_cap,
            "net_r_multiple": net_pnl / planned_risk if planned_risk else None,
            "equity_after_trade_usdt": self.current_equity_usdt + net_pnl,
        }
        self.trades.append(trade)
        self.realized_net_pnl_usdt += net_pnl
        self.last_exit_time_utc = exit_time.isoformat()
        self.strategy_active = True
        return trade

    def status_at(self, now_utc: str | datetime) -> str:
        now = parse_utc(now_utc)
        if self.current_equity_usdt <= 0:
            return "RUIN"
        if self.current_equity_usdt >= self.target_equity_usdt:
            return "HIT_EARLY" if now <= self.end_time else "HIT"
        if now < self.end_time:
            return "IN_PROGRESS"
        return "MISSED" if self.strategy_active else "NOT_EVALUATED"

    def as_dict(self, now_utc: str | datetime) -> dict[str, Any]:
        now = parse_utc(now_utc)
        return {
            "cycle_id": self.cycle_id,
            "cycle_start_utc": self.start_time.isoformat(),
            "cycle_end_utc": self.end_time.isoformat(),
            "measured_at_utc": now.isoformat(),
            "duration_seconds": self.duration_seconds,
            "starting_equity_usdt": round(self.starting_equity_usdt, 8),
            "target_multiplier": self.multiplier,
            "target_equity_usdt": round(self.target_equity_usdt, 8),
            "ending_realized_equity_usdt": round(self.current_equity_usdt, 8),
            "realized_net_pnl_usdt": round(self.realized_net_pnl_usdt, 8),
            "gap_to_target_usdt": round(self.remaining_gap_usdt, 8),
            "trades_closed": len(self.trades),
            "strategy_active": self.strategy_active,
            "status": self.status_at(now),
            "unrealized_pnl_included": False,
            "live_orders_placed": 0,
            "trades": self.trades,
        }
