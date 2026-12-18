# H2X Mission Continuity Anchor

**Checkpoint:** H2X-CP-0007  
**Date:** 18 December 2026  
**Mission boundary:** UTC  
**Response language:** Normal Hindi / Hinglish

## Immutable mission
Initial reference capital is 10 USDT. At each completed UTC hour, the objective is net realized/reconciled equity >= 2.00× the reconciled equity at that hour's start. Reference ladder: 10 → 20 → 40 → 80 → 160 → 320 USDT. Fees, spread, slippage and estimated exit costs count; unrealized P&L does not. Missed hours remain MISSED. This is a target, not a guarantee.

## Canonical repository
- Exact slug: `manish91082-coder/h2x-hourly-double-binance-` (trailing hyphen is part of the verified GitHub name).
- URL: https://github.com/manish91082-coder/h2x-hourly-double-binance-
- Default branch: `main`.
- Canonical project directory: `H2X_HOURLY_DOUBLE/`.
- Created by the project owner on 18 December 2026.
- This is the only active H2X development home.

## Old repository freeze
On 18 December 2026, all 14 old-repository workflow trigger blocks were paused. Schedule, manual dispatch, pull-request and normal-main-push triggers were removed; the old H2X market-watch workflow was included. The Actions run-list check returned zero queued/in-progress runs at verification. Old source, data, workflow definitions and Git history were preserved. Do not resume work in `manish91082-coder/aists-btcusdt-research-runner`.

## Migration scope
Only H2X mission/state/risk documentation, public-data collector, target math, tests, execution logs, and H2X-specific workflows are permitted. No unrelated revenue mission, Dual AI Studio, HD-03/HD-04, Supabase research or other project assets are to be imported.

## Historical source baseline
The H2X suite passed 15/15 and the old parent research suite passed 48/48 in source-repository run [50207147238](https://github.com/manish91082-coder/aists-btcusdt-research-runner/actions/runs/50207147238). This historical success does not replace a passing CI run in this dedicated repository.

## Research truth
- Historical strategy backtest: NOT STARTED.
- Out-of-sample validation: NOT STARTED.
- Forward paper validation: NOT STARTED.
- Repeatable strategy edge: NOT ESTABLISHED.
- Live pilot: NOT AUTHORIZED.
- Private account access/order placement/live trading: DISABLED.
- First dedicated-repository CI and first market snapshot: PENDING.

## Next gates
1. Verify destination file inventory and migration commit.
2. Obtain a passing H2X-only CI run in this repository.
3. Only after CI passes, activate the hourly public-data collector.
4. Audit the first snapshot for schema, freshness, completeness and source timestamps.
5. Begin P1 observation with a 30-day sample; record skipped/missed runs honestly.

## No-drift handoff
Every new session must read this file and `MISSION_STATE.json` first. Never infer completion from workflow creation, a green badge or a market snapshot. Record every gate as PASS, FAIL, BLOCKED or NOT STARTED with evidence. Safety overrides the target; if risk controls make trading impossible, record NO TRADE / MISSED rather than relaxing them.
