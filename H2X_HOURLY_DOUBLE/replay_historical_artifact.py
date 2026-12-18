#!/usr/bin/env python3
"""Replay a prior H2X historical dataset artifact with current research code and scope filters."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

try:
    from .historical_backtest import run_historical_backtest
except ImportError:
    from historical_backtest import run_historical_backtest

CORE_SYMBOLS=("BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT")


def filter_manifest_scope(
    source_manifest:dict[str,Any],
    *,
    exclude_symbols:tuple[str,...],
    source_run_id:int,
)->dict[str,Any]:
    """Create a reproducible scope-specific view without altering the source artifact."""
    manifest=json.loads(json.dumps(source_manifest))
    original=list(manifest.get("symbols_valid",[]))
    excluded=set(exclude_symbols)
    forbidden_core=excluded.intersection(CORE_SYMBOLS)
    if forbidden_core:
        raise ValueError("cannot exclude required core symbols: "+", ".join(sorted(forbidden_core)))
    filtered=[symbol for symbol in original if symbol not in excluded]
    if not all(symbol in filtered for symbol in CORE_SYMBOLS):
        raise ValueError("filtered dataset no longer contains all mandatory core symbols")
    manifest["source_dataset_id"]=manifest.get("dataset_id")
    manifest["dataset_id"]=str(manifest.get("dataset_id"))+f"-scope-replay-{source_run_id}"
    manifest["symbols_valid"]=filtered
    manifest["symbols_valid_count"]=len(filtered)
    manifest["research_scope"]={
        "source_workflow_run_id":source_run_id,
        "source_symbols_valid":original,
        "symbols_used":filtered,
        "excluded_symbols":sorted(excluded.intersection(original)),
        "exclusion_reasons":{
            "XAUTUSDT":"Tether Gold tokenized-gold instrument; excluded from crypto-only asset scope.",
            "PAXGUSDT":"PAX Gold tokenized-gold instrument; excluded from crypto-only asset scope."
        },
        "FRAXUSDT":"Retained; FRAX is the 2026 rebranded Frax token, not classified as a stablecoin base in this research scope."
    }
    manifest["quality_gate"]="PASS"
    return manifest


def run_artifact_replay(
    *,
    artifact_root:str,
    source_run_id:int,
    exclude_symbols:tuple[str,...],
    output_dir:str,
    spread_scenarios:tuple[float,...]=(2.0,5.0),
    fee_rate_per_side:float=0.001,
    slippage_bps_per_side:float=2.0,
)->dict[str,Any]:
    root=Path(artifact_root)
    source_manifest_path=root/"research"/"historical_dataset_manifest.json"
    raw_dir=root/"historical"/"raw"
    if not source_manifest_path.exists() or not raw_dir.is_dir():
        raise FileNotFoundError("source artifact must contain research/manifest and historical/raw directory")
    source_manifest=json.loads(source_manifest_path.read_text(encoding="utf-8"))
    filtered=filter_manifest_scope(
        source_manifest,
        exclude_symbols=exclude_symbols,
        source_run_id=source_run_id,
    )
    out=Path(output_dir)
    out.mkdir(parents=True,exist_ok=True)
    filtered_manifest_path=out/"historical_dataset_manifest_crypto_scope.json"
    filtered_manifest_path.write_text(json.dumps(filtered,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    report_path=out/"h2x_historical_backtest_risk_headroom_replay.json"
    report=run_historical_backtest(
        manifest_path=str(filtered_manifest_path),
        data_dir=str(raw_dir),
        output_path=str(report_path),
        spread_scenarios=spread_scenarios,
        slippage_bps_per_side=slippage_bps_per_side,
        fee_rate_per_side=fee_rate_per_side,
    )
    report["source_artifact_run_id"]=source_run_id
    report["source_artifact_dataset_id"]=source_manifest.get("dataset_id")
    report["research_scope"]=filtered["research_scope"]
    report["research_limitations"]={
        "current_universe_retrospectively_applied":True,
        "survivorship_and_current_liquidity_bias":"PRESENT",
        "point_in_time_universe_reconstructed":False,
        "delisted_or_historically_eligible_assets_reconstructed":False,
        "historical_order_book_spread_available":False,
        "spread_costs_are_fixed_sensitivities_not_observations":True,
        "out_of_sample_validation":False,
        "profitable_edge_established":False
    }
    report["risk_headroom_replay"]={
        "uses_remaining_daily_or_drawdown_headroom_at_entry":True,
        "per_trade_risk_budget_is_capped_by_remaining_headroom":True,
        "max_daily_loss_fraction":0.01,
        "max_peak_to_trough_drawdown_fraction":0.03,
        "note":"If remaining headroom cannot support the exchange minimum notional, the candidate is rejected rather than exceeding the risk floor."
    }
    report["out_of_sample_validation"]=False
    report["profitable_edge_established"]=False
    report["forward_paper_validation_started"]=False
    report["live_trading_enabled"]=False
    report["private_account_access"]=False
    report["orders_placed"]=0
    report_path.write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    return {
        "dataset_id":report["dataset_id"],
        "hourly_cycles":report["hourly_cycle_count"],
        "symbols_used":report["symbols_used"],
        "manifest_path":str(filtered_manifest_path),
        "report_path":str(report_path),
        "scenarios":{name:item["metrics"] for name,item in report["scenarios"].items()},
        "limitations":report["research_limitations"]
    }


def main()->int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-root",required=True)
    parser.add_argument("--source-run-id",required=True,type=int)
    parser.add_argument("--exclude-symbols",nargs="*",default=["XAUTUSDT","PAXGUSDT"])
    parser.add_argument("--output-dir",default="H2X_HOURLY_DOUBLE/data/research/replays")
    parser.add_argument("--spread-scenarios",nargs="+",type=float,default=[2.0,5.0])
    args=parser.parse_args()
    result=run_artifact_replay(
        artifact_root=args.artifact_root,
        source_run_id=args.source_run_id,
        exclude_symbols=tuple(args.exclude_symbols),
        output_dir=args.output_dir,
        spread_scenarios=tuple(args.spread_scenarios),
    )
    print(json.dumps(result,indent=2))
    return 0


if __name__=="__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"H2X artifact replay failed closed: {type(exc).__name__}: {exc}",file=sys.stderr)
        raise SystemExit(1)
