# H2X Mission Continuity Anchor

**Checkpoint:** H2X-CP-0012  
**Date:** 18 December 2026  
**Mission boundary:** UTC  
**Response language:** Normal Hindi / Hinglish

## 1. Immutable mission
Initial reference capital is 10 USDT. At each completed UTC hour, the objective is net realized/reconciled equity >= 2.00× the reconciled equity at that hour's start. Reference ladder: 10 → 20 → 40 → 80 → 160 → 320 USDT. Fees, spread, slippage and estimated exit costs count; unrealized P&L does not. Missed hours remain MISSED. This is an objective, not a guarantee.

## 2. Canonical repository
- Exact slug: `manish91082-coder/h2x-hourly-double-binance-` (trailing hyphen is part of the verified GitHub name).
- URL: https://github.com/manish91082-coder/h2x-hourly-double-binance-
- Default branch: `main`.
- Canonical project directory: `H2X_HOURLY_DOUBLE/`.
- Created by the project owner on 18 December 2026.
- This is the only active H2X development home.

## 3. Old repository freeze
On 18 December 2026, all 14 old-repository workflow trigger blocks were paused. Schedule, manual dispatch, pull-request and normal-main-push triggers were removed; the old H2X market-watch workflow was included. The Actions run-list check returned zero queued/in-progress runs at verification. Old source, data, workflow definitions and Git history were preserved. Do not resume work in `manish91082-coder/aists-btcusdt-research-runner`.

## 4. Migration scope
Only H2X mission/state/risk documentation, public-data collector, target math, tests, execution logs, and H2X-specific workflows are present. No unrelated revenue mission, Dual AI Studio, HD-03/HD-04, Supabase research or other project assets were imported.

## 5. Dedicated-repository CI evidence
- Workflow: `.github/workflows/h2x-ci.yml`.
- Run: [50226699735 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50226699735).
- Commit tested: `de5153004bcf56638d337efaf8d6eee4e0b957b0`.
- Python 3.12 compile check: PASS.
- Initial H2X deterministic tests: 15/15 PASS.
- Latest quality/observation-ledger CI: [50231621863 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50231621863), Python 3.12 compile PASS, **35/35 tests PASS**.
- New validator tests cover partial/missing/duplicate symbols, 60-candle continuity, timestamp grid, private-account flags and nonzero orders.
- CI verifies software checks only; it does not establish trading profitability.

## 6. Public market observation workflow
- Workflow: `.github/workflows/h2x-hourly-market-watch.yml`.
- Schedule: `17 * * * *` UTC, subject to GitHub Actions scheduling delays.
- Manual dispatch: available.
- Data scope: public Binance Spot endpoints for BTCUSDT, ETHUSDT, BNBUSDT and SOLUSDT.
- Expected output: append-only daily JSONL under `H2X_HOURLY_DOUBLE/data/snapshots/`.
- No private API, account balance, order placement or live trading.
- Three push-triggered smoke snapshots are now persisted; first: [50230261517](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50230261517), second: [50230662636](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50230662636), latest regression retry: [50231723128](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50231723128).
- An earlier ledger regression run [50231540123](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50231540123) failed on direct-script import path; the correction was covered by CI 50231621863 and end-to-end retry 50231723128.
- JSONL contains 3 records. Latest is DATA_VALID, 4/4 symbols, 60 closed candles each; the live validator reported PASS.
- Validator: `H2X_HOURLY_DOUBLE/validate_market_snapshot.py`; test module: `tests/test_snapshot_quality.py`.
- Formal 30-day / 720-slot P1 observation: NOT STARTED; all three push-triggered smoke runs are excluded from formal count.
- Scheduled-only ledger: `H2X_HOURLY_DOUBLE/record_observation.py`; expected file: `H2X_HOURLY_DOUBLE/data/observation_ledger.json`. The actual ledger file is currently absent, as required before a real scheduled start.
- Latest push regression showed exact `NO_OP` output and verified that the absent ledger file does not break snapshot persistence.
- First successful scheduled snapshot starts the window. Gaps become immutable MISSED slots. PARTIAL/FAILED, duplicate and late arrivals are preserved without rewriting earlier outcomes. Push/manual smoke events are ignored.
- Both snapshots reported 5 USDT minimum notional per pair, 50% of 10 USDT initial reference capital.

## 7. Research truth
- Historical strategy backtest: NOT STARTED.
- Out-of-sample validation: NOT STARTED.
- Forward paper validation: NOT STARTED.
- Repeatable strategy edge: NOT ESTABLISHED.
- Live pilot: NOT AUTHORIZED.
- Private account access/order placement/live trading: DISABLED.

## 8. Next gates
1. Verify the first actual schedule-triggered observer run creates `observation_ledger.json` and starts P1 only after a quality-valid snapshot.
2. Reconcile every expected slot as SUCCESS, PARTIAL, FAILED or MISSED; gaps, duplicates and late arrivals must not rewrite history.
3. Complete 10 USDT capital feasibility research: minimum notional, fees, spread, slippage, tick/step-size and 0.25% risk-budget compatibility.
4. Only after data and sizing feasibility gates, begin pre-registered cost-aware backtests.
5. No paper/live trading until evidence and authorization gates in `RESEARCH_PLAN.md` and `OPERATING_RULES.md` pass.

## 9. No-drift handoff
Every new session must read this file and `MISSION_STATE.json` first. Never infer completion from a workflow being active, a green badge or a market snapshot. Record each gate with evidence. Safety overrides the target; if controls make trading impossible, record NO TRADE / MISSED rather than relaxing controls.
