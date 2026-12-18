#!/usr/bin/env python3
"""Maintain the formal 720-slot scheduled H2X public-observation ledger."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    from .validate_market_snapshot import validate_snapshot
except ImportError:  # Also support direct script execution from this directory.
    from validate_market_snapshot import validate_snapshot

TARGET_SLOTS = 720
EXPECTED_SYMBOLS = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")


def hour_floor(iso_timestamp: str) -> datetime:
    parsed = datetime.fromisoformat(iso_timestamp.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("collected_at_utc must include timezone")
    return parsed.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def empty_ledger() -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "project": "H2X_HOURLY_DOUBLE",
        "timezone": "UTC",
        "target_days": 30,
        "target_slots": TARGET_SLOTS,
        "formal_window_status": "WAITING_FOR_FIRST_SUCCESSFUL_SCHEDULED_SNAPSHOT",
        "formal_window_start_utc": None,
        "formal_window_end_exclusive_utc": None,
        "prestart_attempts": [],
        "slots": [],
        "duplicate_slot_attempts": [],
        "late_or_out_of_order_attempts": [],
        "post_window_attempts": [],
        "summary": {
            "success_slots": 0,
            "partial_slots": 0,
            "missed_slots": 0,
            "failed_slots": 0,
            "recorded_slots": 0,
            "remaining_slots": TARGET_SLOTS,
        },
    }


def classify_snapshot(snapshot: dict[str, Any]) -> str:
    if snapshot.get("snapshot_status") != "DATA_VALID":
        return "PARTIAL"
    try:
        validate_snapshot(snapshot)
    except (TypeError, ValueError, KeyError):
        return "FAILED"
    return "SUCCESS"


def _attempt_record(snapshot: dict[str, Any], run_id: str | None) -> dict[str, Any]:
    session = snapshot.get("intrahour_session")
    cycle_start = session.get("session_start_utc") if isinstance(session, dict) else None
    slot_anchor = cycle_start or snapshot["collected_at_utc"]
    slot = hour_floor(str(slot_anchor))
    return {
        "slot_utc": slot.isoformat().replace("+00:00", "Z"),
        "cycle_start_utc": cycle_start,
        "status": classify_snapshot(snapshot),
        "collected_at_utc": snapshot["collected_at_utc"],
        "workflow_run_id": run_id,
        "snapshot_status": snapshot.get("snapshot_status"),
        "symbols_valid": snapshot.get("symbols_valid"),
    }


def _slot_datetime(slot_text: str) -> datetime:
    return datetime.fromisoformat(slot_text.replace("Z", "+00:00")).astimezone(timezone.utc)


def _refresh_summary(ledger: dict[str, Any]) -> None:
    counts = {"SUCCESS": 0, "PARTIAL": 0, "MISSED": 0, "FAILED": 0}
    for item in ledger["slots"]:
        status = item.get("status")
        if status in counts:
            counts[status] += 1
    recorded = len(ledger["slots"])
    ledger["summary"] = {
        "success_slots": counts["SUCCESS"],
        "partial_slots": counts["PARTIAL"],
        "missed_slots": counts["MISSED"],
        "failed_slots": counts["FAILED"],
        "recorded_slots": recorded,
        "remaining_slots": max(0, TARGET_SLOTS - recorded),
    }
    if recorded >= TARGET_SLOTS:
        ledger["formal_window_status"] = "COMPLETE"


def record_scheduled_observation(
    snapshot: dict[str, Any],
    ledger: dict[str, Any] | None = None,
    run_id: str | None = None,
) -> tuple[dict[str, Any], str]:
    """Record only schedule-triggered snapshots; never overwrite existing slot outcomes."""
    current = ledger if ledger is not None else empty_ledger()
    _validate_ledger(current)

    attempt = _attempt_record(snapshot, run_id)
    if snapshot.get("trigger_source") != "schedule":
        return current, "IGNORED_NON_SCHEDULED"

    incoming = _slot_datetime(attempt["slot_utc"])
    start_text = current.get("formal_window_start_utc")

    if start_text is None:
        if attempt["status"] != "SUCCESS":
            current["prestart_attempts"].append(attempt)
            if attempt["status"] == "FAILED":
                return current, "PRESTART_FAILED_RECORDED"
            return current, "PRESTART_PARTIAL_RECORDED"
        start = incoming
        end = start + timedelta(hours=TARGET_SLOTS)
        current["formal_window_start_utc"] = start.isoformat().replace("+00:00", "Z")
        current["formal_window_end_exclusive_utc"] = end.isoformat().replace("+00:00", "Z")
        current["formal_window_status"] = "IN_PROGRESS"
        current["slots"].append(attempt)
        _refresh_summary(current)
        return current, "FORMAL_WINDOW_STARTED"

    start = _slot_datetime(start_text)
    end = _slot_datetime(current["formal_window_end_exclusive_utc"])

    if incoming < start:
        current["late_or_out_of_order_attempts"].append(attempt)
        return current, "OUT_OF_ORDER_RECORDED"

    if incoming >= end:
        last = _slot_datetime(current["slots"][-1]["slot_utc"]) if current["slots"] else start - timedelta(hours=1)
        cursor = max(last + timedelta(hours=1), start)
        while cursor < end and len(current["slots"]) < TARGET_SLOTS:
            current["slots"].append({
                "slot_utc": cursor.isoformat().replace("+00:00", "Z"),
                "status": "MISSED",
                "reason": "No persisted scheduled snapshot for expected UTC hour",
                "workflow_run_id": None,
            })
            cursor += timedelta(hours=1)
        current["post_window_attempts"].append(attempt)
        _refresh_summary(current)
        return current, "FORMAL_WINDOW_CLOSED"

    existing = next((x for x in current["slots"] if x["slot_utc"] == attempt["slot_utc"]), None)
    if existing is not None:
        if existing.get("status") == "MISSED":
            late = dict(attempt)
            late["reason"] = "A previously recorded MISSED slot is immutable; late evidence is retained separately."
            current["late_or_out_of_order_attempts"].append(late)
            return current, "LATE_ATTEMPT_FOR_MISSED_SLOT_NOT_BACKFILLED"
        current["duplicate_slot_attempts"].append(attempt)
        return current, "DUPLICATE_SLOT_RECORDED_WITHOUT_OVERWRITE"

    last = _slot_datetime(current["slots"][-1]["slot_utc"])
    if incoming < last:
        current["late_or_out_of_order_attempts"].append(attempt)
        return current, "OUT_OF_ORDER_RECORDED"

    cursor = last + timedelta(hours=1)
    while cursor < incoming and len(current["slots"]) < TARGET_SLOTS:
        current["slots"].append({
            "slot_utc": cursor.isoformat().replace("+00:00", "Z"),
            "status": "MISSED",
            "reason": "No persisted scheduled snapshot for expected UTC hour",
            "workflow_run_id": None,
        })
        cursor += timedelta(hours=1)

    if incoming < end and len(current["slots"]) < TARGET_SLOTS:
        current["slots"].append(attempt)
    _refresh_summary(current)
    return current, attempt["status"]


def _validate_ledger(ledger: dict[str, Any]) -> None:
    if ledger.get("schema_version") != "1.0" or ledger.get("project") != "H2X_HOURLY_DOUBLE":
        raise ValueError("unsupported or mismatched observation ledger")
    if ledger.get("target_slots") != TARGET_SLOTS:
        raise ValueError("target_slots must remain locked at 720")
    for key in ("prestart_attempts", "slots", "duplicate_slot_attempts", "late_or_out_of_order_attempts", "post_window_attempts"):
        if not isinstance(ledger.get(key), list):
            raise ValueError(f"{key} must be a list")


def read_latest_snapshot(path: Path) -> dict[str, Any]:
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        raise ValueError("snapshot JSONL has no records")
    return json.loads(lines[-1])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trigger-source", default=os.getenv("H2X_TRIGGER_SOURCE", "local"))
    parser.add_argument("--run-id", default=os.getenv("GITHUB_RUN_ID"))
    parser.add_argument("--snapshot", default=None)
    parser.add_argument("--ledger", default="H2X_HOURLY_DOUBLE/data/observation_ledger.json")
    args = parser.parse_args()

    if args.trigger_source != "schedule":
        print(json.dumps({"status": "NO_OP", "reason": "Only scheduled runs enter formal P1 observation ledger."}))
        return 0

    snapshot_dir = Path("H2X_HOURLY_DOUBLE/data/snapshots")
    if args.snapshot:
        snapshot_path = Path(args.snapshot)
    else:
        files = sorted(snapshot_dir.glob("*.jsonl"))
        if not files:
            raise FileNotFoundError("no snapshot JSONL files found")
        snapshot_path = files[-1]

    latest = read_latest_snapshot(snapshot_path)
    latest["trigger_source"] = args.trigger_source
    ledger_path = Path(args.ledger)
    ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.exists() else empty_ledger()
    updated, outcome = record_scheduled_observation(latest, ledger, args.run_id)
    updated["last_update_utc"] = datetime.now(timezone.utc).isoformat()
    updated["last_processed_snapshot_path"] = str(snapshot_path)
    updated["last_processed_run_id"] = args.run_id

    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = ledger_path.with_suffix(ledger_path.suffix + ".tmp")
    temporary.write_text(json.dumps(updated, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(ledger_path)
    print(json.dumps({
        "status": outcome,
        "formal_window_status": updated["formal_window_status"],
        "formal_window_start_utc": updated["formal_window_start_utc"],
        "summary": updated["summary"],
    }, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        print(f"H2X observation-ledger update FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
