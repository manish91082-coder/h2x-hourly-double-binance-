#!/usr/bin/env python3
"""Convert historical 1m Spot OHLCV into features and run 60-minute H2X paper cycles."""
from __future__ import annotations

import argparse
import gzip
import json
import math
import statistics
import sys
from dataclasses import asdict
from datetime import datetime,timezone
from pathlib import Path
from typing import Any

try:
    from .strategy_research import StrategyConfig,simulate_cycle
except ImportError:
    from strategy_research import StrategyConfig,simulate_cycle

INTERVAL_MS=60_000


def _ema(values:list[float],period:int)->float:
    if not values:
        raise ValueError("EMA needs values")
    alpha=2.0/(period+1.0)
    current=values[0]
    for item in values[1:]:
        current=alpha*item+(1-alpha)*current
    return current


def _load_candles(path:Path)->list[dict[str,Any]]:
    with gzip.open(path,"rt",encoding="utf-8") as handle:
        rows=[json.loads(line) for line in handle if line.strip()]
    rows.sort(key=lambda item:int(item["open_time_ms"]))
    for index,row in enumerate(rows):
        if index and int(row["open_time_ms"])-int(rows[index-1]["open_time_ms"])!=INTERVAL_MS:
            raise ValueError(f"historical candle gap in {path.name}")
    return rows


def build_feature_row(
    symbol:str,
    candles:list[dict[str,Any]],
    index:int,
    *,
    minimum_notional_usdt:float,
    spread_assumption_bps:float,
)->dict[str,Any]:
    """Build only from candles ending at index; no future candle data is read."""
    if index<59 or index>=len(candles):
        raise ValueError("feature index requires a complete 60-candle lookback")
    window=candles[index-59:index+1]
    closes=[float(x["close"]) for x in window]
    opens=[float(x["open"]) for x in window]
    highs=[float(x["high"]) for x in window]
    lows=[float(x["low"]) for x in window]
    quote_volumes=[float(x["quote_volume"]) for x in window]
    taker_quote=[float(x["taker_buy_quote_volume"]) for x in window]
    if not all(math.isfinite(v) for v in closes+opens+highs+lows+quote_volumes+taker_quote):
        raise ValueError("non-finite historical feature input")
    last=candles[index]
    previous_20=candles[index-20:index]
    prior_volumes=quote_volumes[-21:-1]
    median_volume=statistics.median(prior_volumes)
    total_quote=sum(quote_volumes)
    taker_share=sum(taker_quote)/total_quote if total_quote>0 else 0.0
    ema9=_ema(closes,9)
    ema21=_ema(closes,21)
    ema50=_ema(closes,50)
    trend="UP_TREND" if closes[-1]>ema9>ema21 else (
        "DOWN_TREND" if closes[-1]<ema9<ema21 else "RANGE_OR_MIXED"
    )
    true_ranges=[]
    for candle_index in range(index-13,index+1):
        candle=candles[candle_index]
        previous_close=float(candles[candle_index-1]["close"])
        high=float(candle["high"])
        low=float(candle["low"])
        true_ranges.append(max(high-low,abs(high-previous_close),abs(low-previous_close)))
    atr14=statistics.mean(true_ranges)
    def ret(lookback:int)->float:
        if lookback>=len(closes):
            return (closes[-1]/opens[0]-1.0)*100.0
        return (closes[-1]/closes[-1-lookback]-1.0)*100.0
    previous_high=max(float(x["high"]) for x in previous_20)
    previous_low=min(float(x["low"]) for x in previous_20)
    open_ms=int(last["open_time_ms"])
    close_ms=int(last["close_time_ms"])
    sampled=datetime.fromtimestamp((close_ms+1)/1000,timezone.utc).isoformat()
    return {
        "status":"DATA_VALID",
        "symbol":symbol,
        "sampled_at_utc":sampled,
        "last_candle_open_time_ms":open_ms,
        "last_candle_close_time_ms":close_ms,
        "closed_1m_candles_used":60,
        "first_candle_open_time_ms":int(window[0]["open_time_ms"]),
        "last_closed_price":float(last["close"]),
        "last_candle_open":float(last["open"]),
        "last_candle_high":float(last["high"]),
        "last_candle_low":float(last["low"]),
        "last_candle_close":float(last["close"]),
        "last_candle_base_volume":float(last["base_volume"]),
        "last_candle_quote_volume":float(last["quote_volume"]),
        "last_candle_taker_buy_base_volume":float(last["taker_buy_base_volume"]),
        "last_candle_taker_buy_quote_volume":float(last["taker_buy_quote_volume"]),
        "atr14_usdt":atr14,
        "previous_20m_high":previous_high,
        "previous_20m_low":previous_low,
        "return_1m_pct":ret(1),
        "return_5m_pct":ret(5),
        "return_15m_pct":ret(15),
        "return_60m_pct":ret(60),
        "realized_volatility_60m_pct":math.sqrt(sum(math.log(closes[i]/closes[i-1])**2 for i in range(1,len(closes))))*100.0,
        "quote_volume_60m_usdt":total_quote,
        "taker_buy_share_60m":taker_share,
        "last_minute_volume_ratio_vs_prior_20":float(last["quote_volume"])/median_volume if median_volume>0 else None,
        "ema9":ema9,
        "ema21":ema21,
        "ema50":ema50,
        "trend_context":trend,
        "market_context":"HISTORICAL_FEATURE_ROW_NOT_A_LIVE_SIGNAL",
        "context_is_validated_trade_signal":False,
        "spread_mean_bps":spread_assumption_bps,
        "spread_assumption_source":"FIXED_SENSITIVITY_PROXY_NOT_HISTORICAL_ORDER_BOOK_DATA",
        "minimum_notional_usdt":minimum_notional_usdt,
    }


def _metrics(cycles:list[dict[str,Any]],starting_equity:float)->dict[str,Any]:
    hits=sum(1 for item in cycles if item.get("status")=="HIT")
    total_trades=sum(int(item.get("trades_closed",0)) for item in cycles)
    trade_rows=[trade for cycle in cycles for trade in cycle.get("trades",[])]
    wins=[x for x in trade_rows if float(x.get("net_realized_pnl_usdt",0))>0]
    losses=[x for x in trade_rows if float(x.get("net_realized_pnl_usdt",0))<0]
    gross_profit=sum(float(x["net_realized_pnl_usdt"]) for x in wins)
    gross_loss=abs(sum(float(x["net_realized_pnl_usdt"]) for x in losses))
    equity_curve=[starting_equity]
    for cycle in cycles:
        if "ending_realized_equity_usdt" in cycle:
            equity_curve.append(float(cycle["ending_realized_equity_usdt"]))
    peak=equity_curve[0]
    max_dd=0.0
    for equity in equity_curve:
        peak=max(peak,equity)
        if peak>0:
            max_dd=max(max_dd,(peak-equity)/peak)
    hit_streak=0
    max_hit_streak=0
    miss_streak=0
    max_miss_streak=0
    for cycle in cycles:
        if cycle.get("status")=="HIT":
            hit_streak+=1
            max_hit_streak=max(max_hit_streak,hit_streak)
            miss_streak=0
        else:
            hit_streak=0
            miss_streak+=1
            max_miss_streak=max(max_miss_streak,miss_streak)
    ending=equity_curve[-1]
    return {
        "cycles_total":len(cycles),
        "cycles_hit":hits,
        "cycles_missed":sum(1 for x in cycles if x.get("status")!="HIT"),
        "cycles_risk_stopped":sum(1 for x in cycles if x.get("status") in ("RISK_STOP","RISK_STOP_ALREADY_ACTIVE")),
        "cycle_hit_rate":hits/len(cycles) if cycles else 0.0,
        "total_trades":total_trades,
        "winning_trades":len(wins),
        "losing_trades":len(losses),
        "trade_win_rate":len(wins)/total_trades if total_trades else None,
        "profit_factor":gross_profit/gross_loss if gross_loss>0 else (None if gross_profit==0 else "INF"),
        "gross_profit_usdt":round(gross_profit,8),
        "gross_loss_usdt":round(gross_loss,8),
        "max_drawdown_fraction":round(max_dd,8),
        "max_consecutive_cycle_hits":max_hit_streak,
        "max_consecutive_non_hit_cycles":max_miss_streak,
        "starting_equity_usdt":starting_equity,
        "ending_equity_usdt":round(ending,8),
        "total_net_return_pct":round((ending/starting_equity-1)*100.0,6),
    }


def run_historical_backtest(
    *,
    manifest_path:str,
    data_dir:str,
    output_path:str,
    spread_scenarios:tuple[float,...]=(2.0,5.0),
    slippage_bps_per_side:float=2.0,
    fee_rate_per_side:float=0.001,
    strategy_id:str="momentum_breakout_v1",
)->dict[str,Any]:
    if strategy_id not in ("momentum_breakout_v1", "mean_reversion_v1", "volatility_expansion_v1"):
        raise ValueError("Unregistered research strategy: "+strategy_id)
    manifest=json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if manifest.get("quality_gate")!="PASS":
        raise RuntimeError("historical dataset quality gate did not pass")
    symbols=list(manifest["symbols_valid"])
    lookback_days=int(manifest["lookback_days"])
    warmup_minutes=int(manifest["warmup_minutes"])
    fetch_start=int(manifest["fetch_start_time_ms"])
    evaluation_start=int(manifest["evaluation_start_time_ms"])
    evaluation_end=int(manifest["end_time_ms_exclusive"])
    expected_cycles=lookback_days*24
    cycle_minutes=60
    cycle_ms=cycle_minutes*INTERVAL_MS
    if evaluation_start!=fetch_start+warmup_minutes*INTERVAL_MS:
        raise RuntimeError("dataset warm-up boundary inconsistent")
    if evaluation_end-evaluation_start!=expected_cycles*cycle_ms:
        raise RuntimeError("evaluation window is not an exact whole number of 60-minute cycles")
    expected_candles=(evaluation_end-fetch_start)//INTERVAL_MS

    candle_map:dict[str,list[dict[str,Any]]]={}
    metadata=manifest["results"]
    for symbol in symbols:
        entry=metadata[symbol]
        if entry["status"]!="DATA_VALID":
            continue
        path=Path(data_dir)/f"{symbol}.jsonl.gz"
        candles=_load_candles(path)
        if len(candles)!=expected_candles:
            raise RuntimeError(f"{symbol} candle count mismatch: {len(candles)} vs {expected_candles}")
        if int(candles[0]["open_time_ms"])!=fetch_start or int(candles[-1]["open_time_ms"])+INTERVAL_MS!=evaluation_end:
            raise RuntimeError(f"{symbol} historical date range mismatch")
        candle_map[symbol]=candles

    if not all(symbol in candle_map for symbol in ("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")):
        raise RuntimeError("at least one required core pair missing from historical dataset")

    scenario_reports={}
    for spread in spread_scenarios:
        config=StrategyConfig(
            strategy_id=strategy_id,
            fee_rate_per_side=fee_rate_per_side,
            slippage_bps_per_side=slippage_bps_per_side,
            max_spread_bps=max(5.0,spread),
        )
        cycles=[]
        equity=10.0
        running_peak_equity=equity
        daily_start_equity=equity
        previous_day_bucket=-1
        max_daily_loss_fraction=0.01
        max_drawdown_fraction=0.03
        warmup_index=warmup_minutes
        for cycle_index in range(expected_cycles):
            day_bucket=cycle_index//24
            if day_bucket != previous_day_bucket:
                daily_start_equity=equity
                previous_day_bucket=day_bucket
            start_index=warmup_index+cycle_index*cycle_minutes
            start_ms=evaluation_start+cycle_index*cycle_ms
            cycle_records=[]
            for symbol,candles in candle_map.items():
                row_indices=range(start_index-1,start_index+cycle_minutes)
                minimum=float(metadata[symbol]["minimum_notional_usdt"])
                for candle_index in row_indices:
                    row=build_feature_row(
                        symbol,candles,candle_index,
                        minimum_notional_usdt=minimum,
                        spread_assumption_bps=spread,
                    )
                    cycle_records.append(row)
            cycle_start_utc=datetime.fromtimestamp(start_ms/1000,timezone.utc).isoformat().replace("+00:00","Z")
            daily_loss_floor=daily_start_equity*(1.0-max_daily_loss_fraction)
            drawdown_floor=running_peak_equity*(1.0-max_drawdown_fraction)
            max_loss_floor=max(daily_loss_floor,drawdown_floor)
            if equity <= max_loss_floor:
                result={
                    "cycle_id":f"historical-{cycle_index+1:04d}",
                    "strategy_id":config.strategy_id,
                    "status":"RISK_STOP_ALREADY_ACTIVE",
                    "cycle_start_utc":cycle_start_utc,
                    "cycle_end_utc":datetime.fromtimestamp((start_ms+cycle_ms)/1000,timezone.utc).isoformat().replace("+00:00","Z"),
                    "starting_equity_usdt":round(equity,8),
                    "target_equity_usdt":round(equity*2.0,8),
                    "max_loss_floor_usdt":round(max_loss_floor,8),
                    "risk_stop_triggered":True,
                    "ending_realized_equity_usdt":round(equity,8),
                    "trades_closed":0,
                    "trades":[],
                }
            else:
                result=simulate_cycle(
                    cycle_records,
                    cycle_id=f"historical-{cycle_index+1:04d}",
                    cycle_start_utc=cycle_start_utc,
                    starting_equity_usdt=equity,
                    config=config,
                    max_loss_floor_usdt=max_loss_floor,
                )
            cycles.append(result)
            equity=float(result["ending_realized_equity_usdt"])
            running_peak_equity=max(running_peak_equity,equity)
        scenario_reports[f"spread_{spread:g}bps"]={
            "spread_assumption_bps":spread,
            "spread_source":"FIXED_SENSITIVITY_PROXY_NOT_HISTORICAL_ORDER_BOOK_DATA",
            "fee_rate_per_side":fee_rate_per_side,
            "slippage_bps_per_side":slippage_bps_per_side,
            "strategy_config":asdict(config),
            "risk_limits":{
                "max_daily_loss_fraction":max_daily_loss_fraction,
                "max_peak_to_trough_drawdown_fraction":max_drawdown_fraction,
                "daily_period_cycles":24,
                "risk_floor_applied_inside_each_cycle":True
            },
            "metrics":_metrics(cycles,10.0),
            "cycle_results":cycles,
        }

    report={
        "project":"H2X_HOURLY_DOUBLE",
        "dataset_id":manifest["dataset_id"],
        "research_mode":"HISTORICAL_PAPER_BACKTEST_ONLY",
        "strategy_id":strategy_id,
        "initial_capital_usdt":10.0,
        "hourly_target_multiple":2.0,
        "hourly_cycle_count":expected_cycles,
        "symbols_used":list(candle_map),
        "historical_data_source":"Binance public Spot one-minute OHLCV klines",
        "historical_spread_warning":"Order-book spread is not stored in public klines; fixed 2bps and 5bps sensitivity assumptions are not observed historical spread data.",
        "universe_selection_provenance":{
            "method":"Current Binance exchangeInfo and current 24h ticker volume ranking",
            "applied_retrospectively":True,
            "point_in_time_universe_reconstructed":False,
            "delisted_historical_symbols_included":False,
            "survivorship_and_current_liquidity_bias":"PRESENT",
            "warning":"This is an in-sample baseline using a current screened universe; it is not an unbiased point-in-time universe test."
        },
        "daily_loss_limit_fraction":0.01,
        "max_peak_to_trough_drawdown_limit_fraction":0.03,
        "scenarios":scenario_reports,
        "backtest_is_out_of_sample_validation":False,
        "profitable_edge_established":False,
        "forward_paper_validation_started":False,
        "live_trading_enabled":False,
        "private_account_access":False,
        "orders_placed":0,
        "conclusion":"RESEARCH_RESULT_ONLY_NOT_A_LIVE_SIGNAL_OR_PROFITABILITY_GUARANTEE",
    }
    target=Path(output_path)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    return report


def main()->int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest",required=True)
    parser.add_argument("--data-dir",required=True)
    parser.add_argument("--output",default="H2X_HOURLY_DOUBLE/data/research/h2x_historical_backtest.json")
    parser.add_argument("--spreads-bps",nargs="+",type=float,default=[2.0,5.0])
    parser.add_argument("--slippage-bps-per-side",type=float,default=2.0)
    parser.add_argument("--fee-rate-per-side",type=float,default=0.001)
    parser.add_argument("--strategy-id",choices=["momentum_breakout_v1","mean_reversion_v1","volatility_expansion_v1"],default="momentum_breakout_v1")
    args=parser.parse_args()
    report=run_historical_backtest(
        manifest_path=args.manifest,data_dir=args.data_dir,output_path=args.output,
        spread_scenarios=tuple(args.spreads_bps),slippage_bps_per_side=args.slippage_bps_per_side,
        fee_rate_per_side=args.fee_rate_per_side,strategy_id=args.strategy_id,
    )
    print(json.dumps({
        "dataset_id":report["dataset_id"],
        "hourly_cycle_count":report["hourly_cycle_count"],
        "symbols_used":report["symbols_used"],
        "scenarios":{name:scenario["metrics"] for name,scenario in report["scenarios"].items()},
        "conclusion":report["conclusion"],
    },indent=2))
    return 0


if __name__=="__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"H2X historical backtest failed closed: {type(exc).__name__}: {exc}",file=sys.stderr)
        raise SystemExit(1)
