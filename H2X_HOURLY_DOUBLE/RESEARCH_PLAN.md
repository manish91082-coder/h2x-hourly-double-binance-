# H2X Research and Execution Plan

## Current execution checkpoint — H2X-CP-0012 (18 December 2026)
- Dedicated-repository CI: PASS, Python 3.12 compile and 24/24 deterministic tests.
- Two operational public-data smoke snapshots: PASS, 4/4 symbols and 60 closed 1m candles per symbol, persisted to GitHub.
- New post-persistence validator: PASS in live hosted workflow run 50230662636; partial/stale/malformed snapshots fail the data-quality step after persistence.
- Scheduled-only 720-slot ledger: implemented in `record_observation.py`; tests cover prestart attempts, first-success window start, gap/MISSED creation, partial/failed slots, duplicate protection, late-arrival non-backfill and 720-slot completion.
- Latest dedicated CI: [50231621863 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50231621863), 35/35 tests PASS.
- Non-scheduled push regression run [50231723128 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50231723128): ledger returns NO_OP, absent ledger path does not break persistence, post-persistence validator passes.
- Previous regression failure [50231540123](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50231540123) caught a direct-execution import issue, fixed and verified.
- Formal P1 observation window: NOT STARTED; three push-triggered smoke snapshots do not count. The observation ledger file remains absent until the first successful scheduled event.
- Formal target: 30 days / 720 expected hourly slots. Reconcile each slot as SUCCESS, PARTIAL, FAILED or MISSED; never omit missed runs or convert partial data into success.
- Micro-capital feasibility warning: all four watched pairs reported 5 USDT minimum notional in the first snapshot, equal to 50% of the 10 USDT reference equity. The proposed 0.25% risk ceiling equals 0.025 USDT. Trading remains blocked until fees, spread, slippage, tick/step-size and minimum-notional compatibility are proven together.
- Both smoke snapshots are operational tests and do not count as any of the formal 720 scheduled observations.


## P0 — Canonical mission and safe bootstrap
Deliverables: continuity, state JSON, rules, math tests, hourly public-data collector and scheduled workflow.
Exit gate: files committed; deterministic tests pass; first public snapshot is source-timestamped and validated.
Status at CP-0001: bootstrap prepared; first workflow run not yet verified.

## P1 — Market observation and data integrity
- Collect hourly snapshots for BTCUSDT, ETHUSDT, BNBUSDT and SOLUSDT.
- Store Binance server time, exchange status, current filters/min notional, best bid/ask, spread and statistics from last 60 closed one-minute candles.
- Record collection time, endpoint, per-symbol errors and schema validation.
- Observe for at least 30 days; 720 hourly observations is an intended sample count, not a guarantee that every scheduled run occurs.
- GitHub scheduled workflow is approximate, not an exchange clock. Schedule at minute 17 UTC rather than minute 00 because GitHub documents potential schedule delays/dropped runs under high load.
- `record_observation.py` updates the formal ledger only for `schedule` events; workflow_dispatch and push-triggered smoke snapshots do not count.
- First quality-valid scheduled snapshot anchors the 720-slot window. Missing hours discovered at the next observation are recorded as MISSED; duplicate and late arrivals are kept separately and never overwrite an earlier slot.
- PARTIAL snapshots are persisted before the post-persistence validator fails the clean-data gate; the ledger retains the PARTIAL status. A DATA_VALID-labelled record that fails the full quality validator is recorded FAILED, not SUCCESS.

## P2 — Historical data acquisition
- Use Binance's official public-data repository/archive for personal, non-production historical research only.
- Record exact archive URL, product, symbol, interval, date range, file size and SHA-256 checksum.
- Check timestamps, duplicates, gaps, OHLC consistency, volume and schema.
- Respect Binance Public Data terms, including non-commercial and redistribution restrictions. Do not use those archives to power a commercial product or paid signals.
- Keep Spot and derivatives data separate. Initial H2X scope remains Spot.

## P3 — Baselines and strategy hypotheses
Pre-register hypotheses before examining held-out data:
1. No-trade baseline and simple buy/hold reference.
2. Trend/momentum continuation.
3. Breakout with volatility and liquidity filters.
4. Regime-filtered mean reversion.
5. Cost-aware volatility expansion.
6. ML/meta-model only if it adds reproducible out-of-sample value over simpler baselines.

Each experiment defines universe, timestamps, features, parameters, order timing, fill model, risk sizing, stop/exit logic and acceptance metrics before evaluation.

## P4 — Cost-aware simulation and robustness
Include applicable maker/taker fees, spread, slippage, partial fills, latency, min notional, tick/step size and rejected orders. Use next executable prices, not a convenient candle close. Use chronological train/validation/test splits and walk-forward tests. Preserve a final untouched holdout.

Report net/gross return separately, hourly target hit rate, consecutive HIT streak, max drawdown, downside tail, losing streak, risk of ruin, profit factor, expectancy, trade count, exposure, turnover, fees, spread, slippage, missed fills and parameter/cost sensitivity.

A strategy is not suitable for H2X merely because average return is positive. Test whether the 100% net hourly hurdle was met out of sample, how often, and with what drawdown/ruin profile. A historic hit does not imply repeatability.

## P5 — Forward paper validation
Only after P4 passes:
- Run a minimum 30-day forward paper trial.
- Use live public market data, simulated orders and pessimistic fills.
- Reconcile hourly equity and costs.
- Report missing runs and target misses; never backfill absent results as wins.
- Compare paper results with locked backtest expectations.

## P6 — Restricted live pilot review
Not enabled. Requires P1–P5 evidence and independent audit, robust positive out-of-sample edge after conservative costs, account-specific fee/filter verification, tested kill switch and reconciliation, separate explicit user authorization, Spot-only API, withdrawals disabled, IP restriction and hard capital-loss limit.

A verified 2× every-hour system may remain unachievable. If evidence rejects the objective under the risk envelope, report it honestly rather than escalating risk.
