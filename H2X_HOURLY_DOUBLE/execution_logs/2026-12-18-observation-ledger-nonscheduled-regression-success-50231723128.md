# Observation-Ledger Non-Scheduled Regression — 18 December 2026

## Regression trigger and result
- Request ID: `H2X-LEDGER-NON-SCHEDULE-REGRESSION-20261218-04`.
- Trigger: GitHub `push` event, intentionally not a scheduled event.
- Workflow run: [50231723128 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50231723128).
- All steps passed: deterministic tests, public-data collector, observation-ledger no-op, snapshot persistence and post-persistence quality validator.
- The ledger step output was exactly: `{"status": "NO_OP", "reason": "Only scheduled runs enter formal P1 observation ledger."}`
- No observation ledger file was created by this push-triggered smoke run.
- GitHub tree verification: ledger file absent; formal 30-day observation remains unstarted.

## Snapshot evidence
- File: `H2X_HOURLY_DOUBLE/data/snapshots/2026-12-18.jsonl`.
- Record count after this run: 3.
- Latest record time: `2026-12-18T05:22:40.081002Z`.
- Trigger source: `push`.
- Status: DATA_VALID; symbols valid: 4/4; 60 closed 1m candles per symbol.
- `orders_placed=0`; `private_account_access=false`.
- Latest blob SHA: `5fb8f58fd201cf92d2ec145484e802910f18be62`.
- Snapshot persistence commit: `ba456413d8966c3caa948bc40c68611480d2c18d`.

## CI and correction history
- Latest dedicated CI after ledger import correction: [50231621863 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50231621863), 35/35 tests PASS, Python compile PASS.
- Earlier regression attempt [50231540123 FAILURE](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50231540123) caught a Python package import-path issue in direct script execution. The import fallback was corrected and then the repeated push-trigger run succeeded.
- The failure did not persist a snapshot and did not create or mutate the formal ledger.

## Formal-observation policy reaffirmed
Only GitHub `schedule` events update `H2X_HOURLY_DOUBLE/data/observation_ledger.json`. Push and manual-dispatch smoke runs are ignored. The formal 720-slot window starts only on the first scheduled snapshot that passes the full quality validator. The three successful push-triggered smoke records count as 0/720 formal slots.
