# H2X: 10 USDT → 2× per completed UTC hour

**Canonical repository:** `manish91082-coder/h2x-hourly-double-binance-`  
**Operating mode:** Research-only, public market data.  
**Mission checkpoint:** H2X-CP-0008.

## Locked objective

Initial reference capital: **10 USDT**. The mission objective is at least **2.00× net realized/reconciled equity at the close of every completed UTC hour**, measured from that hour's reconciled starting equity. Reference ladder: 10 → 20 → 40 → 80 → 160 → 320 USDT.

This is an unusually aggressive research objective, not a forecast or guarantee. Missed hours are recorded as MISSED. Unrealized P&L does not count. Fees, spread, slippage and exit costs count.

## Current engineering status

- Dedicated repository migration completed for H2X-only material.
- Dedicated CI: **PASS**, Python 3.12 compile check and **15/15 tests** in [run 50226699735](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50226699735).
- H2X hourly public-data workflow is configured separately from CI, scheduled at minute 17 UTC, and manual dispatch is available.
- Binance public Spot market-data endpoints only; no private-account credentials, no order placement, no live trading.
- Historical strategy backtest, out-of-sample validation and forward paper validation are not complete. A profitable edge has **not** been established.
- The old multi-project repository remains frozen: 14/14 workflow trigger blocks paused at last verification.

## Repository map

- [Mission continuity](H2X_HOURLY_DOUBLE/CONTINUITY.md)
- [Machine-readable state](H2X_HOURLY_DOUBLE/MISSION_STATE.json)
- [Hindi/Hinglish status](H2X_HOURLY_DOUBLE/PROJECT_STATUS_HI.md)
- [Operating rules](H2X_HOURLY_DOUBLE/OPERATING_RULES.md)
- [Research plan](H2X_HOURLY_DOUBLE/RESEARCH_PLAN.md)
- [Market-data collector](H2X_HOURLY_DOUBLE/collect_market_snapshot.py)
- [Deterministic target math](H2X_HOURLY_DOUBLE/math_engine.py)
- [Execution logs](H2X_HOURLY_DOUBLE/execution_logs/)

## Local validation

```bash
python -m compileall -q H2X_HOURLY_DOUBLE
python -m unittest discover -s H2X_HOURLY_DOUBLE/tests -v
```

Collect one public snapshot with:

```bash
python H2X_HOURLY_DOUBLE/collect_market_snapshot.py
```

The collector appends JSONL under `H2X_HOURLY_DOUBLE/data/snapshots/`. Output is not a trade signal and cannot place orders.

## Workflow isolation

Only H2X deterministic CI and the H2X public-data observer run here. Data snapshot commits are excluded from the CI path filter to avoid rerunning the full test suite on every hourly JSONL append. No old revenue mission, Dual AI Studio, HD-03/HD-04, Supabase history research or unrelated workflow is included. Safety rules take precedence over the hourly target.
