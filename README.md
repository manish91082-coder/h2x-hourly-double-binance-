# H2X: 10 USDT → 2× per completed UTC hour

**Canonical repository:** `manish91082-coder/h2x-hourly-double-binance-`  
**Operating mode:** Research-only, public market data.  
**Mission checkpoint:** H2X-CP-0007.

## Locked objective

Initial reference capital: **10 USDT**. The objective is at least **2.00× net realized/reconciled equity at the close of every completed UTC hour**, measured from that hour's reconciled starting equity. Reference ladder: 10 → 20 → 40 → 80 → 160 → 320 USDT.

This is an unusually aggressive research objective, not a forecast or guarantee. Missed hours are recorded as MISSED. Unrealized P&L does not count. Fees, spread, slippage and exit costs count.

## Current verified boundaries

- This is the sole canonical H2X repository, separate from the old multi-project research repository.
- The old repository's 14 workflow triggers were paused on 18 December 2026; its source and history remain preserved as an archive.
- Binance public Spot market-data endpoints only.
- No Binance private-account credentials are configured; no orders are placed; live trading is disabled.
- Historical strategy backtest, out-of-sample validation and forward paper validation are not complete. A profitable edge has **not** been established.
- The source-repository H2X tests previously passed 15/15. Dedicated-repository CI must independently pass.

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

Only H2X deterministic CI and the H2X public-data observer belong here. No old ₹10-crore mission, Dual AI Studio, HD-03/HD-04, Supabase history research or unrelated workflow is included. Safety rules take precedence over the hourly target.
