# H2X Research Mission — 10 USDT → 2× per completed UTC hour

**Canonical repository:** `manish91082-coder/h2x-hourly-double-binance-`  
**Checkpoint:** H2X-CP-0012.

## Objective and boundaries

At each completed UTC hour, the objective is at least 2.00× net realized/reconciled equity from that hour's reconciled starting equity, beginning with a 10 USDT reference. This is not a guaranteed return.

Public Binance Spot market-data research only. No private account credentials, order placement or live trading. No forced entries, Martingale, averaging down, borrowing, margin or leverage.

## Current evidence

- Dedicated CI run [50231621863 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50231621863): 35/35 tests PASS, compile PASS.
- Three operational push-triggered smoke snapshots collected and persisted to `data/snapshots/2026-12-18.jsonl`.
- Latest non-scheduled ledger no-op regression [50231723128 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50231723128): snapshot collection, no-op ledger decision, JSONL persistence and post-persistence quality gate all pass.
- An earlier attempt [50231540123 FAILED](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50231540123) exposed a Python import-path defect. It was fixed and the retry passed.
- Formal 720-slot observation ledger is implemented. Formal 30-day window has not started; the ledger file remains absent until the first quality-valid scheduled event. Push/manual smoke snapshots do not count.
- Four watched pairs report 5 USDT minimum notional, 50% of 10 USDT initial reference equity. Trading is blocked pending complete fees/spread/slippage/quantity-filter compatibility analysis.
- Backtest NOT STARTED; out-of-sample edge NOT ESTABLISHED; paper validation NOT STARTED.

## Files

- `CONTINUITY.md`: execution handoff and current truth.
- `MISSION_STATE.json`: machine-readable state.
- `OPERATING_RULES.md`: risk and deployment controls.
- `RESEARCH_PLAN.md`: evidence gates.
- `collect_market_snapshot.py`: public market collector.
- `validate_market_snapshot.py`: fail-closed snapshot quality gate.
- `record_observation.py`: immutable scheduled 720-slot ledger.
- `math_engine.py`: target and risk-budget calculations.
- `tests/`: deterministic offline tests.
- `execution_logs/`: immutable evidence logs.

## Validation

```bash
python -m compileall -q H2X_HOURLY_DOUBLE
python -m unittest discover -s H2X_HOURLY_DOUBLE/tests -v
python H2X_HOURLY_DOUBLE/validate_market_snapshot.py
```
