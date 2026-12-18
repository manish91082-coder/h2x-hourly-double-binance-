# H2X: 10 USDT → 2× per completed UTC hour

**Canonical repository:** `manish91082-coder/h2x-hourly-double-binance-`  
**Current checkpoint:** H2X-CP-0012 | 18 December 2026.

## Locked objective

Initial reference capital: **10 USDT**. At every completed UTC hour, the objective is at least **2.00× net realized/reconciled equity** versus that hour's reconciled starting equity. Reference ladder: 10 → 20 → 40 → 80 → 160 → 320 USDT. Fees, spread, slippage and exit costs count; unrealized P&L does not. This is a research objective, not a guarantee.

## Verified engineering status

- Dedicated-repository CI: **35/35 tests PASS**, Python 3.12 compile PASS, run [50231621863](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50231621863).
- Three operational push-triggered public-data smoke snapshots are persisted; each passed 4/4 symbol and 60-closed-candle validation.
- Latest smoke run [50231723128 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50231723128): ledger no-op, JSONL persistence and quality gate all passed.
- One earlier ledger regression attempt [50231540123 FAILED](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50231540123) exposed a direct-script import issue; corrected and verified by run 50231723128.
- The 720-slot scheduled observation ledger is implemented and tested. The actual ledger file is not yet created; it must be created only on a scheduled event that passes the full snapshot validator.
- Formal 30-day / 720-slot P1 observation window: **NOT STARTED**; current formal count is 0/720.
- Each watched pair reported 5 USDT minimum notional in all smoke snapshots, equal to 50% of the 10 USDT reference capital. Trading feasibility remains blocked pending full cost/filter sizing research.
- Historical backtest NOT STARTED; out-of-sample edge NOT ESTABLISHED; forward paper validation NOT STARTED; live trading DISABLED.

## Core project files

- [Mission continuity](H2X_HOURLY_DOUBLE/CONTINUITY.md)
- [Machine-readable state](H2X_HOURLY_DOUBLE/MISSION_STATE.json)
- [Hindi/Hinglish status](H2X_HOURLY_DOUBLE/PROJECT_STATUS_HI.md)
- [Operating rules](H2X_HOURLY_DOUBLE/OPERATING_RULES.md)
- [Research plan](H2X_HOURLY_DOUBLE/RESEARCH_PLAN.md)
- [Public market collector](H2X_HOURLY_DOUBLE/collect_market_snapshot.py)
- [Snapshot quality validator](H2X_HOURLY_DOUBLE/validate_market_snapshot.py)
- [720-slot observation ledger updater](H2X_HOURLY_DOUBLE/record_observation.py)
- [Deterministic target math](H2X_HOURLY_DOUBLE/math_engine.py)
- [Execution logs](H2X_HOURLY_DOUBLE/execution_logs/)

## Local validation

```bash
python -m compileall -q H2X_HOURLY_DOUBLE
python -m unittest discover -s H2X_HOURLY_DOUBLE/tests -v
python H2X_HOURLY_DOUBLE/validate_market_snapshot.py
```

## Automation boundaries

Only H2X deterministic CI and the H2X public-data observer are configured. The observer runs at minute 17 UTC, subject to GitHub scheduling delays, and supports manual dispatch plus an audited request-file trigger. Only events with `github.event_name == schedule` enter the formal observation ledger.

The ledger has 720 hourly slots across 30 days. The first scheduled snapshot passing full quality validation starts the window. Gaps become immutable MISSED slots; partial/failed quality results remain visible; duplicate and late arrivals never overwrite earlier slot outcomes. Push/manual smoke runs are excluded.

All data collection uses public Binance Spot endpoints only. No private account keys, account balances, order placement or live trading.
