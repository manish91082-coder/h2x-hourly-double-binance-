# H2X: 10 USDT → 2× per completed UTC hour

**Canonical repository:** `manish91082-coder/h2x-hourly-double-binance-`  
**Current checkpoint:** H2X-CP-0010 | 18 December 2026.

## Locked objective

Initial reference capital: **10 USDT**. At every completed UTC hour, the objective is at least **2.00× net realized/reconciled equity** versus that hour's reconciled starting equity. Reference ladder: 10 → 20 → 40 → 80 → 160 → 320 USDT. Fees, spread, slippage and exit costs count; unrealized P&L does not.

This is a research objective, not a forecast or guarantee. A missed hour remains MISSED. Safety rules take precedence over the target.

## Verified engineering status

- Dedicated-repository CI: **24/24 tests PASS**, Python 3.12 compile PASS, run [50230593776](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50230593776).
- Two operational public-data smoke snapshots persisted successfully, 4/4 watchlist symbols valid and 60 closed one-minute candles each.
- Post-persistence quality gate verified live: [run 50230662636 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50230662636).
- Latest data: [2026-12-18.jsonl](H2X_HOURLY_DOUBLE/data/snapshots/2026-12-18.jsonl), currently two smoke records.
- Formal 30-day / 720-slot scheduled observation window: **NOT STARTED**. The manual smoke records are excluded.
- Each watched pair reported 5 USDT minimum notional in both snapshots, equal to 50% of the 10 USDT reference capital. Trading feasibility is blocked pending full cost/filter sizing research.
- Historical backtest NOT STARTED; out-of-sample edge NOT ESTABLISHED; forward paper validation NOT STARTED; live trading DISABLED.

## Core project files

- [Mission continuity](H2X_HOURLY_DOUBLE/CONTINUITY.md)
- [Machine-readable state](H2X_HOURLY_DOUBLE/MISSION_STATE.json)
- [Hindi/Hinglish status](H2X_HOURLY_DOUBLE/PROJECT_STATUS_HI.md)
- [Operating rules](H2X_HOURLY_DOUBLE/OPERATING_RULES.md)
- [Research plan](H2X_HOURLY_DOUBLE/RESEARCH_PLAN.md)
- [Public market collector](H2X_HOURLY_DOUBLE/collect_market_snapshot.py)
- [Snapshot quality validator](H2X_HOURLY_DOUBLE/validate_market_snapshot.py)
- [Deterministic target math](H2X_HOURLY_DOUBLE/math_engine.py)
- [Execution logs](H2X_HOURLY_DOUBLE/execution_logs/)

## Local validation

```bash
python -m compileall -q H2X_HOURLY_DOUBLE
python -m unittest discover -s H2X_HOURLY_DOUBLE/tests -v
python H2X_HOURLY_DOUBLE/validate_market_snapshot.py
```

## Automation boundaries

Only H2X deterministic CI and the H2X public-data observer are configured. The hourly observer runs at minute 17 UTC, subject to GitHub scheduling delays, and supports manual dispatch plus an audited request-file trigger. It uses public Binance Spot endpoints only. No private account keys, account balances, order placement or live trading.

Partial snapshot records are preserved for audit, but the post-persistence validator marks them as a failed data-quality run. Only a fully valid four-symbol record passes.
