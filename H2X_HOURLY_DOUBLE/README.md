# H2X: 10 USDT → 2× per completed UTC hour

**Canonical repository:** `manish91082-coder/h2x-hourly-double-binance-`  
**Checkpoint:** H2X-CP-0007.

## Objective
At every completed UTC hour, net realized/reconciled equity should reach at least 2.00× the reconciled equity at that hour's start, beginning from 10 USDT. Fees, spread, slippage and exit costs count. Unrealized profit does not. A missed hour is recorded as MISSED. This is an objective, not a guarantee.

## Operating boundary
- Binance public Spot market-data research only.
- No private-account API credentials, order placement or live trading.
- Strategy edge NOT ESTABLISHED; backtest, out-of-sample and paper validation remain pending.
- No forced entries, Martingale, averaging down, borrowing, margin or leverage.
- Safety and data validity take precedence over the target.

## Contents
`CONTINUITY.md` is the canonical handoff; `MISSION_STATE.json` is the machine-readable state; `OPERATING_RULES.md` contains controls; `RESEARCH_PLAN.md` contains the evidence plan; `collect_market_snapshot.py` collects public data; `math_engine.py` contains deterministic target math; `tests/` contains offline tests; `execution_logs/` preserves dated evidence.

## Validate locally
```bash
python -m compileall -q H2X_HOURLY_DOUBLE
python -m unittest discover -s H2X_HOURLY_DOUBLE/tests -v
```

The first successful scheduled run will create `data/snapshots/`. Snapshots are observation data, not trade signals.
