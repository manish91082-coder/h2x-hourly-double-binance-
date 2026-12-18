# H2X: 10 USDT → 2× within every 60-minute cycle

**Canonical repository:** `manish91082-coder/h2x-hourly-double-binance-`  
**Checkpoint:** H2X-CP-0013 | 18 December 2026.

## Locked objective
Start with 10 USDT. Within each completed **60-minute cycle**, net realized/reconciled equity after commissions, spread, slippage and exit costs must reach at least 2.00× that cycle's reconciled starting equity. Reference ladder: 10 → 20 → 40 → 80 → 160 → 320 USDT. The system is not restricted to one scan or one trade per hour: multiple sequential trades may be evaluated during the cycle. This is an objective, not a guaranteed return.

## Continuous intrahour engine
- Active scheduled workflow: `.github/workflows/h2x-intrahour-engine.yml`, cron `22 * * * *` UTC.
- Each scheduled session runs for 3600 seconds after market-universe and initial-data warm-up.
- Best bid/ask sampling target: every 5 seconds. Closed 1-minute feature refresh: every 60 seconds.
- Dynamic universe: up to 30 eligible USDT Spot pairs; BTCUSDT, ETHUSDT, BNBUSDT and SOLUSDT are mandatory.
- Additional pairs require >=1,000,000 USDT 24h quote volume and effective minimum order size <=10 USDT. Stablecoin-base, leveraged and tokenized-equity-like assets are excluded.
- Compressed per-symbol feature logs, a session manifest and a validated four-core-symbol snapshot are persisted.
- Paper accounting supports multiple sequential trades but never overlapping positions. No paper strategy is active yet.

## Verified engineering status
- CI [50236869206 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50236869206): Python compile PASS, 53/53 tests PASS.
- Hardened 60-second smoke [50236334496 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50236334496): 12/12 expected book polls with data, zero missed; 30-symbol universe; 60 feature records; core snapshot DATA_VALID 4/4; post-persistence validator PASS.
- [Session manifest](H2X_HOURLY_DOUBLE/data/intrahour/2026-12-18/session_50236334496.json).
- Formal observation: NOT STARTED; push smoke does not count. First valid scheduled 3600-second session starts the 720-cycle / 30-day ledger.
- Historical backtest NOT STARTED; out-of-sample edge NOT ESTABLISHED; forward paper validation NOT STARTED; live trading DISABLED.

## Capital feasibility
Recent core-symbol metadata showed 5 USDT minimum notional, 50% of 10 USDT reference capital. The 0.25% per-trade risk ceiling equals 0.025 USDT at 10 USDT. Fees, spread, slippage, stop distance and quantity-step compatibility must be proven before any strategy activation.

## Core files
- [Continuity](H2X_HOURLY_DOUBLE/CONTINUITY.md) · [Mission state](H2X_HOURLY_DOUBLE/MISSION_STATE.json) · [Hindi status](H2X_HOURLY_DOUBLE/PROJECT_STATUS_HI.md)
- [Operating rules](H2X_HOURLY_DOUBLE/OPERATING_RULES.md) · [Research plan](H2X_HOURLY_DOUBLE/RESEARCH_PLAN.md)
- [Intrahour observer](H2X_HOURLY_DOUBLE/intrahour_observer.py) · [Paper cycle](H2X_HOURLY_DOUBLE/intrahour_cycle.py)
- [Quality validator](H2X_HOURLY_DOUBLE/validate_market_snapshot.py) · [720-cycle ledger](H2X_HOURLY_DOUBLE/record_observation.py)

```bash
python -m compileall -q H2X_HOURLY_DOUBLE
python -m unittest discover -s H2X_HOURLY_DOUBLE/tests -v
python H2X_HOURLY_DOUBLE/validate_market_snapshot.py
```


## CP-0014 research update
- Latest CI [#50244885666 PASS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50244885666): 75/75 tests.
- 1-day historical smoke [#50244630452 PASS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50244630452): four core symbols, 24 cycles, 0/24 target hits under both 2bps and 5bps spread assumptions.
- 30-day/30-symbol baseline [#50245022114](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50245022114) was in progress at last verification, in the historical OHLCV download step.
- Current top-30 universe applied retrospectively has survivorship/current-liquidity bias; historical spread assumptions are proxies, not observed spreads.
