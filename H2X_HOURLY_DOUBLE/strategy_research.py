#!/usr/bin/env python3
"""Cost-aware, deterministic H2X paper backtest for sequential 60-minute cycles.

This module only simulates historical closed-candle data. It never submits orders.
Entry signals are evaluated after a candle closes and fills are simulated no earlier
than the next candle open. If stop and target are both touched in one candle, stop wins.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import sys
from collections import defaultdict
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


@dataclass(frozen=True)
class StrategyConfig:
    strategy_id: str = "momentum_breakout_v1"
    fee_rate_per_side: float = 0.001
    slippage_bps_per_side: float = 2.0
    max_spread_bps: float = 5.0
    min_return_5m_pct: float = 0.10
    min_return_15m_pct: float = 0.15
    min_taker_buy_share: float = 0.53
    min_volume_ratio: float = 1.30
    breakout_buffer_bps: float = 2.0
    atr_stop_multiple: float = 1.50
    reward_multiple: float = 2.0
    max_holding_bars: int = 5
    risk_fraction_per_trade: float = 0.0025
    max_position_fraction: float = 0.50
    initial_minimum_notional_usdt: float = 5.0


def _num(row: dict[str, Any], key: str, default: float | None = None) -> float | None:
    value = row.get(key, default)
    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _utc_timestamp_ms(value: str) -> int:
    """Parse an explicit ISO-8601 timestamp and return UTC epoch milliseconds."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("cycle_start_utc must be a non-empty ISO-8601 timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("cycle_start_utc must include an explicit timezone")
    return int(parsed.astimezone(timezone.utc).timestamp() * 1000)


def candidate_signal(row: dict[str, Any], config: StrategyConfig = StrategyConfig()) -> dict[str, Any] | None:
    """Dispatch a registered research hypothesis; unknown identifiers fail closed."""
    if config.strategy_id == "momentum_breakout_v1":
        return momentum_breakout_signal(row, config)
    if config.strategy_id in ("mean_reversion_v1", "volatility_expansion_v1"):
        return comparative_signal(row, config)
    raise ValueError(f"Unregistered research strategy: {config.strategy_id}")


def comparative_signal(row: dict[str, Any], config: StrategyConfig) -> dict[str, Any] | None:
    """Fixed development hypotheses; not validated trading strategies."""
    symbol = row.get("symbol")
    if row.get("status") != "DATA_VALID" or not isinstance(symbol, str) or not symbol.endswith("USDT"):
        return None
    spread, close, atr, ret5 = (_num(row, k) for k in (
        "spread_mean_bps", "last_candle_close", "atr14_usdt", "return_5m_pct"))
    if any(v is None for v in (spread, close, atr, ret5)):
        return None
    if not (0 <= spread <= config.max_spread_bps and close > 0 and atr > 0):
        return None
    if config.strategy_id == "mean_reversion_v1":
        ret15, ema9, ema21 = (_num(row, k) for k in ("return_15m_pct", "ema9", "ema21"))
        if any(v is None for v in (ret15, ema9, ema21)):
            return None
        if not (ret15 <= -0.20 and ret5 >= 0.10 and 0 < ema9 < close < ema21):
            return None
        score = ret5
    elif config.strategy_id == "volatility_expansion_v1":
        high, volume = (_num(row, k) for k in ("previous_20m_high", "last_minute_volume_ratio_vs_prior_20"))
        if high is None or volume is None:
            return None
        if not (high > 0 and close > high * 1.0002 and volume >= 1.5 and ret5 >= 0.10):
            return None
        score = ret5 + min(volume, 5.0) * 0.2
    else:
        raise ValueError("Unregistered comparative strategy")
    return {
        "strategy_id": config.strategy_id, "symbol": symbol, "side": "LONG",
        "signal_score": score, "signal_close_time_ms": int(row["last_candle_close_time_ms"]),
        "signal_close": close, "atr14_usdt": atr, "spread_mean_bps": spread,
        "minimum_notional_usdt": _num(row, "minimum_notional_usdt", config.initial_minimum_notional_usdt),
        "entry_rule": "next_closed-candle open after signal candle close",
        "exit_rule": f"stop={config.atr_stop_multiple:.2f}x ATR14; target={config.reward_multiple:.2f}R; time stop={config.max_holding_bars} bars",
    }


def momentum_breakout_signal(row: dict[str, Any], config: StrategyConfig) -> dict[str, Any] | None:
    """Return a descriptive, preregistered momentum-breakout candidate after bar close."""
    if row.get("status") != "DATA_VALID":
        return None
    symbol = row.get("symbol")
    if not isinstance(symbol, str) or not symbol.endswith("USDT"):
        return None

    spread = _num(row, "spread_mean_bps")
    ret5 = _num(row, "return_5m_pct")
    ret15 = _num(row, "return_15m_pct")
    taker = _num(row, "taker_buy_share_60m")
    volume_ratio = _num(row, "last_minute_volume_ratio_vs_prior_20")
    close = _num(row, "last_candle_close")
    ema9 = _num(row, "ema9")
    ema21 = _num(row, "ema21")
    ema50 = _num(row, "ema50")
    previous_high = _num(row, "previous_20m_high")
    atr14 = _num(row, "atr14_usdt")

    required = (spread, ret5, ret15, taker, volume_ratio, close, ema9, ema21, ema50, previous_high, atr14)
    if any(value is None for value in required):
        return None
    if spread < 0 or spread > config.max_spread_bps:
        return None
    if row.get("trend_context") != "UP_TREND":
        return None
    if not (close > ema9 > ema21 > ema50):
        return None
    if ret5 < config.min_return_5m_pct or ret15 < config.min_return_15m_pct:
        return None
    if taker < config.min_taker_buy_share or volume_ratio < config.min_volume_ratio:
        return None
    if close <= previous_high * (1.0 + config.breakout_buffer_bps / 10_000.0):
        return None
    if atr14 <= 0:
        return None

    # A deterministic ranking score for simultaneous cross-sectional candidates.
    score = (ret5 * 0.35) + (ret15 * 0.25) + ((taker - 0.5) * 100.0 * 0.20) + (
        min(volume_ratio, 5.0) * 0.20
    )
    return {
        "strategy_id": config.strategy_id,
        "symbol": symbol,
        "side": "LONG",
        "signal_score": score,
        "signal_close_time_ms": int(row["last_candle_close_time_ms"]),
        "signal_close": close,
        "atr14_usdt": atr14,
        "spread_mean_bps": spread,
        "minimum_notional_usdt": _num(row, "minimum_notional_usdt", config.initial_minimum_notional_usdt),
        "entry_rule": "next_closed-candle open after signal candle close",
        "exit_rule": f"stop={config.atr_stop_multiple:.2f}x ATR14; target={config.reward_multiple:.2f}R; time stop={config.max_holding_bars} bars",
    }


def _execution_fraction(spread_bps: float, slippage_bps: float) -> float:
    if not all(math.isfinite(x) and x >= 0 for x in (spread_bps, slippage_bps)):
        raise ValueError("spread/slippage must be finite and non-negative")
    return spread_bps / 20_000.0 + slippage_bps / 10_000.0


def _close_trade(position: dict[str, Any], raw_exit_price: float, exit_time_ms: int, reason: str,
                 config: StrategyConfig) -> dict[str, Any]:
    friction = _execution_fraction(position["spread_bps"], config.slippage_bps_per_side)
    exit_exec = raw_exit_price * (1.0 - friction)
    exit_notional = position["quantity"] * exit_exec
    exit_fee = exit_notional * config.fee_rate_per_side
    gross = (exit_exec - position["entry_exec_price"]) * position["quantity"]
    net = gross - position["entry_fee_usdt"] - exit_fee
    total_costs = position["entry_fee_usdt"] + exit_fee
    return {
        "trade_id": position["trade_id"],
        "strategy_id": config.strategy_id,
        "symbol": position["symbol"],
        "side": "LONG",
        "signal_close_time_ms": position["signal_close_time_ms"],
        "entry_time_ms": position["entry_time_ms"],
        "exit_time_ms": exit_time_ms,
        "entry_exec_price": position["entry_exec_price"],
        "raw_exit_trigger_price": raw_exit_price,
        "exit_exec_price": exit_exec,
        "quantity": position["quantity"],
        "entry_notional_usdt": position["entry_notional_usdt"],
        "gross_pnl_usdt": gross,
        "entry_fee_usdt": position["entry_fee_usdt"],
        "exit_fee_usdt": exit_fee,
        "total_fees_usdt": total_costs,
        "net_realized_pnl_usdt": net,
        "planned_risk_usdt": position["planned_risk_usdt"],
        "risk_budget_applied_usdt": position["risk_budget_applied_usdt"],
        "risk_headroom_before_entry_usdt": position["risk_headroom_before_entry_usdt"],
        "net_r_multiple": net / position["planned_risk_usdt"] if position["planned_risk_usdt"] > 0 else None,
        "bars_held": position["bars_held"],
        "exit_reason": reason,
    }


def simulate_cycle(
    records: Iterable[dict[str, Any]],
    *,
    cycle_id: str,
    cycle_start_utc: str,
    starting_equity_usdt: float = 10.0,
    config: StrategyConfig = StrategyConfig(),
    max_loss_floor_usdt: float | None = None,
) -> dict[str, Any]:
    """Simulate one 60-minute cycle using next-candle fills, costs and an optional hard equity floor."""
    if not math.isfinite(starting_equity_usdt) or starting_equity_usdt <= 0:
        raise ValueError("starting equity must be positive and finite")
    if max_loss_floor_usdt is not None and (
        not math.isfinite(max_loss_floor_usdt) or max_loss_floor_usdt < 0
    ):
        raise ValueError("max_loss_floor_usdt must be finite and non-negative")
    if config.fee_rate_per_side < 0 or config.risk_fraction_per_trade <= 0:
        raise ValueError("invalid fee or risk settings")
    if config.atr_stop_multiple <= 0 or config.reward_multiple <= 0 or config.max_holding_bars <= 0:
        raise ValueError("stop, reward and holding settings must be positive")

    cycle_start_ms = _utc_timestamp_ms(cycle_start_utc)
    cycle_end_ms = cycle_start_ms + 60 * 60_000

    # Deduplicate repeated feature refreshes for the same symbol/candle.
    # Keep the latest sampled snapshot; one closed candle can create at most one signal.
    unique_rows: dict[tuple[str, int], dict[str, Any]] = {}
    for raw_row in records:
        if raw_row.get("status") != "DATA_VALID":
            continue
        row = dict(raw_row)
        symbol = row.get("symbol")
        open_value = row.get("last_candle_open_time_ms")
        if not isinstance(symbol, str) or open_value is None:
            continue
        try:
            candle_open_ms = int(open_value)
        except (TypeError, ValueError):
            continue
        key = (symbol, candle_open_ms)
        existing = unique_rows.get(key)
        sampled_at = str(row.get("sampled_at_utc", ""))
        existing_sampled_at = str(existing.get("sampled_at_utc", "")) if existing else ""
        if existing is None or sampled_at >= existing_sampled_at:
            unique_rows[key] = row

    rows = list(unique_rows.values())
    rows.sort(key=lambda row: (int(row["last_candle_open_time_ms"]), str(row["symbol"])))
    if not rows:
        return {
            "cycle_id": cycle_id,
            "strategy_id": config.strategy_id,
            "status": "PARTIAL",
            "reason": "No valid feature records",
            "starting_equity_usdt": starting_equity_usdt,
            "target_equity_usdt": starting_equity_usdt * 2.0,
            "ending_equity_usdt": starting_equity_usdt,
            "trades": [],
        }

    by_symbol: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_time: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        open_ms = int(row["last_candle_open_time_ms"])
        by_symbol[str(row["symbol"])].append(row)
        by_time[open_ms].append(row)
    for symbol_rows in by_symbol.values():
        symbol_rows.sort(key=lambda row: int(row["last_candle_open_time_ms"]))

    pending: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for symbol, symbol_rows in by_symbol.items():
        for index in range(len(symbol_rows) - 1):
            signal_row = symbol_rows[index]
            next_row = symbol_rows[index + 1]
            signal_open_ms = int(signal_row["last_candle_open_time_ms"])
            next_open_ms = int(next_row["last_candle_open_time_ms"])
            # Do not bridge missing minutes or delayed/stale observations with a fictional fill.
            if next_open_ms != signal_open_ms + 60_000:
                continue
            signal = candidate_signal(signal_row, config)
            if signal is None:
                continue
            entry_time = next_open_ms
            pending[entry_time].append({"signal": signal, "entry_row": next_row})

    equity = starting_equity_usdt
    target = starting_equity_usdt * 2.0
    trades: list[dict[str, Any]] = []
    rejected_entries: list[dict[str, Any]] = []
    position: dict[str, Any] | None = None
    next_trade_id = 1
    def attempt_open(candidate: dict[str, Any], bar_time: int) -> dict[str, Any] | None:
        nonlocal next_trade_id
        signal = candidate["signal"]
        row = candidate["entry_row"]
        symbol = signal["symbol"]
        if int(row["last_candle_open_time_ms"]) != bar_time:
            return None
        raw_open = _num(row, "last_candle_open")
        atr14 = signal["atr14_usdt"]
        spread = signal["spread_mean_bps"]  # Pre-entry spread proxy.
        if raw_open is None or raw_open <= 0 or atr14 <= 0 or spread is None:
            rejected_entries.append({"symbol":symbol,"reason":"Missing/invalid next-candle execution data"})
            return None

        friction = _execution_fraction(spread, config.slippage_bps_per_side)
        entry_exec = raw_open * (1.0 + friction)
        stop_distance = max(config.atr_stop_multiple * atr14, entry_exec * 0.001)
        stop_trigger = entry_exec - stop_distance
        if stop_trigger <= 0:
            rejected_entries.append({"symbol":symbol,"reason":"Invalid stop price"})
            return None
        stop_exec = stop_trigger * (1.0 - friction)
        per_unit_risk = (
            entry_exec - stop_exec
            + entry_exec * config.fee_rate_per_side
            + stop_exec * config.fee_rate_per_side
        )
        if per_unit_risk <= 0:
            rejected_entries.append({"symbol":symbol,"reason":"Invalid cost-adjusted unit risk"})
            return None

        base_risk_budget = equity * config.risk_fraction_per_trade
        risk_headroom = (
            math.inf if max_loss_floor_usdt is None
            else max(0.0, equity - max_loss_floor_usdt)
        )
        # The next position may use only the risk headroom remaining above
        # the daily-loss / peak-drawdown floor, never the full budget blindly.
        risk_budget = min(base_risk_budget, risk_headroom)
        if risk_budget <= 1e-12:
            rejected_entries.append({
                "symbol":symbol,
                "reason":"No risk headroom remaining above daily/drawdown floor",
                "risk_headroom_usdt":risk_headroom,
                "max_loss_floor_usdt":max_loss_floor_usdt,
            })
            return None

        position_cap = equity * config.max_position_fraction
        quantity_by_risk = risk_budget / per_unit_risk
        quantity_by_position = position_cap / entry_exec
        quantity = min(quantity_by_risk, quantity_by_position)
        entry_notional = quantity * entry_exec
        minimum_notional = _num(row, "minimum_notional_usdt", config.initial_minimum_notional_usdt)
        if minimum_notional is None or entry_notional + 1e-9 < minimum_notional:
            rejected_entries.append({
                "symbol":symbol,
                "reason":"Risk-sized position falls below exchange minimum notional",
                "risk_sized_notional_usdt":entry_notional,
                "minimum_notional_usdt":minimum_notional,
                "risk_budget_usdt":risk_budget,
            })
            return None

        planned_risk = quantity * per_unit_risk
        if planned_risk > risk_budget + 1e-9:
            rejected_entries.append({"symbol":symbol,"reason":"Planned loss exceeds risk budget"})
            return None
        entry_fee = entry_notional * config.fee_rate_per_side
        target_trigger = entry_exec + config.reward_multiple * stop_distance
        position = {
            "trade_id":f"{cycle_id}-{next_trade_id:03d}",
            "symbol":symbol,
            "signal_close_time_ms":signal["signal_close_time_ms"],
            "entry_time_ms":bar_time,
            "entry_exec_price":entry_exec,
            "entry_notional_usdt":entry_notional,
            "entry_fee_usdt":entry_fee,
            "quantity":quantity,
            "stop_trigger":stop_trigger,
            "target_trigger":target_trigger,
            "planned_risk_usdt":planned_risk,
            "risk_cap_limit_usdt":base_risk_budget,
            "risk_budget_applied_usdt":risk_budget,
            "risk_headroom_before_entry_usdt":risk_headroom if math.isfinite(risk_headroom) else None,
            "spread_bps":spread,
            "bars_held":0,
        }
        next_trade_id += 1
        return position

    def check_exit(open_position: dict[str, Any], row: dict[str, Any]) -> tuple[float,str] | None:
        raw_open = _num(row, "last_candle_open")
        high = _num(row, "last_candle_high")
        low = _num(row, "last_candle_low")
        close = _num(row, "last_candle_close")
        if raw_open is None or raw_open <= 0 or high is None or low is None or close is None:
            return None
        open_position["bars_held"] += 1
        stop_hit = low <= open_position["stop_trigger"]
        target_hit = high >= open_position["target_trigger"]
        # Conservative intrabar rule: when both barriers touch, assume stop happened first.
        if stop_hit:
            return min(raw_open, open_position["stop_trigger"]), "STOP"
        if target_hit:
            return open_position["target_trigger"], "TARGET"
        if open_position["bars_held"] >= config.max_holding_bars:
            return close, "TIME_EXIT"
        return None

    for bar_time in sorted(by_time):
        if bar_time < cycle_start_ms or bar_time >= cycle_end_ms:
            continue
        bars = by_time[bar_time]
        exited_this_bar = False

        if position is not None:
            held_row = next((row for row in bars if row.get("symbol") == position["symbol"]), None)
            if held_row is not None:
                exit_check = check_exit(position, held_row)
                if exit_check is not None:
                    exit_price, exit_reason = exit_check
                    trade = _close_trade(position, exit_price, int(held_row["last_candle_close_time_ms"]), exit_reason, config)
                    trades.append(trade)
                    equity += trade["net_realized_pnl_usdt"]
                    position = None
                    exited_this_bar = True
                    if equity >= target or (
                        max_loss_floor_usdt is not None and equity <= max_loss_floor_usdt
                    ):
                        break

        if position is None and not exited_this_bar and equity < target and (
            max_loss_floor_usdt is None or equity > max_loss_floor_usdt
        ):
            candidates = pending.get(bar_time, [])
            candidates = sorted(candidates,key=lambda item:(-item["signal"]["signal_score"],item["signal"]["symbol"]))
            for candidate in candidates:
                opened = attempt_open(candidate,bar_time)
                if opened is not None:
                    position = opened
                    # Evaluate the entry candle after the next-open fill.
                    entry_bar = candidate["entry_row"]
                    exit_check = check_exit(position,entry_bar)
                    if exit_check is not None:
                        exit_price, exit_reason = exit_check
                        trade = _close_trade(position, exit_price, int(entry_bar["last_candle_close_time_ms"]), exit_reason, config)
                        trades.append(trade)
                        equity += trade["net_realized_pnl_usdt"]
                        position = None
                        if equity >= target or (
                            max_loss_floor_usdt is not None and equity <= max_loss_floor_usdt
                        ):
                            break
                    break

    if position is not None:
        last_row = next(
            (row for row in reversed(by_symbol[position["symbol"]]) if int(row["last_candle_open_time_ms"]) < cycle_end_ms),
            None,
        )
        if last_row is not None:
            closing_price = _num(last_row,"last_candle_close")
            if closing_price is not None:
                trade = _close_trade(position,closing_price,int(last_row["last_candle_close_time_ms"]),"CYCLE_END",config)
                trades.append(trade)
                equity += trade["net_realized_pnl_usdt"]

    net_pnl = equity - starting_equity_usdt
    risk_stop_triggered = (
        max_loss_floor_usdt is not None and equity <= max_loss_floor_usdt + 1e-9
    )
    if risk_stop_triggered:
        status = "RISK_STOP"
    elif equity >= target:
        status = "HIT"
    elif trades:
        status = "MISSED"
    else:
        status = "MISSED_NO_QUALIFIED_TRADE"

    wins = sum(1 for trade in trades if trade["net_realized_pnl_usdt"] > 0)
    losses = sum(1 for trade in trades if trade["net_realized_pnl_usdt"] <= 0)
    return {
        "cycle_id":cycle_id,
        "strategy_id":config.strategy_id,
        "status":status,
        "cycle_start_utc":cycle_start_utc,
        "cycle_end_utc":datetime.fromtimestamp(cycle_end_ms / 1000, timezone.utc).isoformat().replace("+00:00","Z"),
        "starting_equity_usdt":round(starting_equity_usdt,8),
        "target_equity_usdt":round(target,8),
        "max_loss_floor_usdt":round(max_loss_floor_usdt,8) if max_loss_floor_usdt is not None else None,
        "risk_stop_triggered":risk_stop_triggered,
        "ending_realized_equity_usdt":round(equity,8),
        "net_realized_pnl_usdt":round(net_pnl,8),
        "net_return_pct":round((net_pnl/starting_equity_usdt)*100.0,6),
        "target_multiple_achieved":round(equity/starting_equity_usdt,8),
        "trades_closed":len(trades),
        "winning_trades":wins,
        "losing_or_breakeven_trades":losses,
        "win_rate":wins/len(trades) if trades else None,
        "unfilled_or_rejected_candidates":len(rejected_entries),
        "rejected_candidates":rejected_entries,
        "entry_fee_rate_per_side":config.fee_rate_per_side,
        "slippage_bps_per_side":config.slippage_bps_per_side,
        "unrealized_pnl_included":False,
        "live_orders_placed":0,
        "paper_orders_are_simulated":True,
        "trades":trades,
    }


def read_records(path: Path) -> list[dict[str, Any]]:
    opener = gzip.open if path.name.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", nargs="+", required=True, help="One or more persisted session .jsonl.gz files")
    parser.add_argument("--starting-equity-usdt", type=float, default=10.0)
    parser.add_argument("--fee-rate-per-side", type=float, default=0.001)
    parser.add_argument("--slippage-bps-per-side", type=float, default=2.0)
    parser.add_argument("--output", default="H2X_HOURLY_DOUBLE/data/backtests/latest_candidate_v1.json")
    args = parser.parse_args()

    config = StrategyConfig(
        fee_rate_per_side=args.fee_rate_per_side,
        slippage_bps_per_side=args.slippage_bps_per_side,
    )
    results = []
    equity = args.starting_equity_usdt
    for filename in args.files:
        path = Path(filename)
        records = read_records(path)
        session_id = path.name.replace("session_","").replace(".jsonl.gz","")
        manifest_path = path.with_name(f"session_{session_id}.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
        duration = float(manifest.get("duration_seconds_actual",0.0))
        start_utc = manifest.get("session_start_utc",records[0].get("sampled_at_utc") if records else None)
        if duration < 3500:
            results.append({"cycle_id":session_id,"status":"INSUFFICIENT_SESSION_LENGTH","duration_seconds_actual":duration,"trades_closed":0})
            continue
        result = simulate_cycle(records,cycle_id=session_id,cycle_start_utc=start_utc,starting_equity_usdt=equity,config=config)
        results.append(result)
        equity = result["ending_realized_equity_usdt"]

    report = {
        "project":"H2X_HOURLY_DOUBLE",
        "research_mode":"HISTORICAL_PAPER_BACKTEST_ONLY",
        "strategy_config":asdict(config),
        "cycles":results,
        "cycles_total":len(results),
        "cycles_hit":sum(1 for x in results if x.get("status")=="HIT"),
        "cycles_missed":sum(1 for x in results if x.get("status") in ("MISSED","MISSED_NO_QUALIFIED_TRADE")),
        "cycles_insufficient":sum(1 for x in results if x.get("status")=="INSUFFICIENT_SESSION_LENGTH"),
        "ending_reconciled_equity_usdt":round(equity,8),
        "live_trading_enabled":False,
        "live_orders_placed":0,
        "note":"Research hypothesis only. No live or forward paper orders. A smoke session is not a qualifying 60-minute backtest cycle."
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(json.dumps({"output":str(output),"cycles_total":report["cycles_total"],"cycles_hit":report["cycles_hit"],"cycles_missed":report["cycles_missed"],"cycles_insufficient":report["cycles_insufficient"],"ending_equity":report["ending_reconciled_equity_usdt"]},indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"H2X candidate backtest failed closed: {type(exc).__name__}: {exc}",file=sys.stderr)
        raise SystemExit(1)
