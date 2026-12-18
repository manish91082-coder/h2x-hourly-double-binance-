# H2X Research Mission — 10 USDT → 2× within every 60-minute cycle

**Canonical repository:** `manish91082-coder/h2x-hourly-double-binance-`  
**Checkpoint:** H2X-CP-0013.

## Objective
At each completed 60-minute cycle, net realized/reconciled equity after all costs must be >=2.00× that cycle's starting equity. The system continuously observes the market and may evaluate multiple sequential trades. One active position maximum; no forced entry. The target is not guaranteed.

## Continuous market engine
- Scheduled workflow: `.github/workflows/h2x-intrahour-engine.yml`, active, cron `22 * * * *` UTC.
- 3600-second session begins after initial universe/data warm-up.
- Order-book target sample every 5 seconds; closed 1m feature refresh every 60 seconds.
- Up to 30 eligible USDT Spot pairs. Four core pairs remain mandatory.
- Exclusions include stablecoin-base, leveraged and tokenized-equity-like pairs; effective minimum order size must fit <=10 USDT.
- Session output includes compressed features, a session manifest and core data-quality snapshot.

## Verified evidence
- Latest CI [50236869206 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50236869206): 53/53 tests PASS.
- Hardened smoke [50236334496 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50236334496): duration 62.017s after warm-up; 12/12 5-second polls with data; zero missed; 30 pairs; 60 feature records; 4/4 core snapshot valid; validator PASS.
- Paper cycle in smoke: NOT_EVALUATED; no strategy active, no paper trades and no live orders.
- Formal 30-day / 720-cycle observation: NOT STARTED; first successful scheduled full cycle starts it. Cycle slot is anchored to `session_start_utc`.
- Historical backtest NOT STARTED; out-of-sample edge NOT ESTABLISHED; forward paper validation NOT STARTED.
- Core pair min notional recently 5 USDT; trading remains blocked pending complete cost/risk compatibility analysis.

## Project files
`CONTINUITY.md`, `MISSION_STATE.json`, `OPERATING_RULES.md`, `RESEARCH_PLAN.md`, `intrahour_observer.py`, `intrahour_cycle.py`, `record_observation.py`, `validate_market_snapshot.py`, `tests/`, `execution_logs/`.


## CP-0014 historical research
The 1-day/four-core integration smoke completed with full OHLCV coverage and 24 cycles; both spread assumptions produced 0/24 target hits. The 30-day/30-symbol workflow is running at https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50245022114. The current-universe retrospective sample carries survivorship/current-liquidity bias and is not out-of-sample validation.
