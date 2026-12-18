"""Deterministic target maths for H2X. No network or exchange-order functionality."""
from __future__ import annotations

HOURLY_MULTIPLIER = 2.0
INITIAL_CAPITAL_USDT = 10.0


def hourly_target(starting_equity: float) -> float:
    """Net equity required at hour close to meet a 2x target."""
    if starting_equity <= 0:
        raise ValueError("starting_equity must be positive")
    return round(float(starting_equity) * HOURLY_MULTIPLIER, 8)


def strict_ladder(initial_equity: float = INITIAL_CAPITAL_USDT, hours: int = 0) -> list[float]:
    """Return the initial balance and strict 2**n reference ladder."""
    if initial_equity <= 0:
        raise ValueError("initial_equity must be positive")
    if hours < 0:
        raise ValueError("hours cannot be negative")
    return [round(float(initial_equity) * (HOURLY_MULTIPLIER ** n), 8) for n in range(hours + 1)]


def assess_hour(starting_equity: float, ending_realized_equity: float) -> dict[str, float | str]:
    """Assess one hour. Ending equity must already be net of all costs."""
    if starting_equity <= 0:
        raise ValueError("starting_equity must be positive")
    if ending_realized_equity < 0:
        raise ValueError("ending_realized_equity cannot be negative")
    target = hourly_target(starting_equity)
    achieved = float(ending_realized_equity)
    return {
        "starting_equity_usdt": round(float(starting_equity), 8),
        "target_equity_usdt": target,
        "ending_realized_equity_usdt": round(achieved, 8),
        "net_return_pct": round((achieved / float(starting_equity) - 1.0) * 100.0, 6),
        "gap_to_target_usdt": round(max(0.0, target - achieved), 8),
        "status": "HIT" if achieved >= target else "MISSED",
    }


def maximum_trade_risk_usdt(equity: float, risk_fraction: float = 0.0025) -> float:
    """Proposed maximum planned loss for research sizing, including estimated costs."""
    if equity <= 0:
        raise ValueError("equity must be positive")
    if not 0 < risk_fraction <= 0.01:
        raise ValueError("risk_fraction must be > 0 and <= 1%")
    return round(float(equity) * risk_fraction, 8)
