# H2X Research and Execution Plan

## Current checkpoint — H2X-CP-0013 (18 December 2026)

### Mission definition
- Initial reference capital: 10 USDT.
- Objective: at the end of each completed 60-minute cycle, net realized/reconciled equity after all fees, spread, slippage and exit costs must be at least 2.00× that cycle's starting equity.
- Multiple sequential trades may be evaluated inside the 60-minute window. The mission is not one trade or one scan per hour.
- One concurrent position maximum. No forced entry. No Martingale, averaging down, leverage or margin.
- This is an objective, not a guaranteed return.

### Verified intrahour infrastructure
- Scheduled workflow: `.github/workflows/h2x-intrahour-engine.yml`, active, cron `22 * * * *` UTC.
- Each scheduled run operates for 3600 seconds after market-universe and initial-data warm-up.
- Book ticker target interval 5 seconds; closed-1m feature refresh 60 seconds.
- Up to 30 liquid USDT Spot pairs. Four core pairs (BTCUSDT, ETHUSDT, BNBUSDT, SOLUSDT) are mandatory.
- Additional symbols require at least 1,000,000 USDT 24h quote volume and effective minimum order size <=10 USDT. The effective floor combines exchange notional and LOT_SIZE/MARKET_LOT_SIZE minimum quantity × last price.
- Stablecoin-base, leveraged and tokenized-equity-like assets are excluded.
- Per-minute features include returns, realized volatility, quote volume, taker-buy share, volume ratio, EMA9/21/50 and descriptive context; these are not validated trade signals.
- Session outputs: compressed per-symbol feature rows, session manifest and validated 4-core-symbol quality snapshot.
- Hardened smoke [50236334496 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50236334496): 12 expected book polls, 12 actual with data, zero missed, 30-symbol universe, 60 compressed records, core 4/4 valid, quality validator PASS.
- CI [50236869206 SUCCESS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50236869206): Python compile PASS, 53/53 tests PASS.
- Smoke is a 60-second infrastructure test only; it is not a full 60-minute run, a paper trade, or evidence of 2× profitability.

### Paper-cycle engine
- `intrahour_cycle.py` supports multiple sequential closed paper trades and reconciles net realized P&L after entry fee, exit fee and slippage.
- It enforces one position at a time, 0.25% planned loss cap per trade and 50% maximum position fraction.
- When the cycle target is reached, further entries in that cycle are blocked.
- No strategy is activated yet. Current smoke cycle = NOT_EVALUATED; paper trades = 0.

### Formal 30-day observation
- Target: 30 days / 720 scheduled 60-minute cycles.
- Only GitHub schedule events update the formal ledger; push/manual smoke events are excluded.
- Slot anchor uses `intrahour_session.session_start_utc` when present, so the cycle is labelled to its start hour, not its collection-end time.
- First quality-valid scheduled 3600-second cycle starts the formal window.
- Gaps become immutable MISSED; PARTIAL/FAILED remain visible; duplicates and late arrivals never rewrite history.
- Ledger file remains absent; formal count 0/720.

### Capital feasibility blocker
- Core pairs recently reported 5 USDT minimum notional, 50% of the 10 USDT starting reference.
- Proposed per-trade planned-loss ceiling is 0.25% of cycle starting equity (0.025 USDT at 10 USDT).
- Fees, spread, slippage, stop distance and quantity-step compatibility must be demonstrated together before a strategy activates.
- Actual account fee tier has not been verified.

## P0 — Instrumentation and state governance
Status: PASS for public-data observer smoke; first scheduled full 3600-second run pending.
Deliverables: continuous observer, intrahour cycle accounting, strict universe filters, compressed evidence, 720-cycle ledger, quality gate and continuity.
Exit gate: scheduled full-session run completes, persists outputs, starts formal ledger and passes quality checks.

## P1 — Formal continuous observation
- Begin at the first quality-valid scheduled 3600-second cycle.
- Collect 5-second book observations and 60-second feature refreshes for the screened universe.
- Reconcile each completed cycle as SUCCESS, PARTIAL, FAILED or MISSED.
- Target 30 days / 720 cycles; no missing results may be silently omitted.
- Store UTC cycle-start/end times, universe membership, quote volume, current filters, bid/ask, spread statistics, candle features and data-quality result.

## P2 — Historical data and execution-cost model
- Acquire historical Spot klines and, where available, trade/book data for the screened universe.
- Record source URLs, symbol, interval, date range, file size and SHA-256.
- Model account fee tier, maker/taker fills, spread, slippage, partial fills, latency, minimum notional, quantity step and rejected orders.
- Do not assume a candle-close fill if the signal needs that same close.
- Keep Spot separate from derivatives and respect source licensing/redistribution restrictions.

## P3 — Multi-trade strategy research
Pre-register hypotheses before validation/holdout:
1. No-trade baseline.
2. Momentum continuation with trend + taker-flow + spread filter.
3. Volatility breakout with volume expansion and liquidity gate.
4. Regime-filtered mean reversion with strict stops.
5. Cross-sectional relative-strength rotation across screened USDT assets.
6. Hybrid ensemble only if it adds reproducible out-of-sample net value over simple baselines.

Each candidate defines entry/exit rules, timeouts, exact position sizing, fee/slippage model, max sequential trades per cycle, one-position enforcement, stops, daily/drawdown rules, no-trade conditions and cycle-level realized-equity reconciliation.

The key metric is the fraction of complete 60-minute cycles meeting the 2× net hurdle, alongside worst-cycle loss, maximum drawdown, ruin risk, cost sensitivity and regime stability. Do not optimise only for one lucky hour.

## P4 — Chronological backtest and robustness
- Chronological train/validation/test and walk-forward splits.
- Untouched final holdout.
- Conservative execution cost, delay and partial-fill simulation.
- Report net/gross return separately, cycle HIT rate, missed cycles, consecutive streak, max drawdown, downside tail, losing streak, profit factor, expectancy, turnover, fee, spread, slippage, trade count and exposure.
- A positive average return is not enough. Test how often 2× net actually occurs within 60 minutes and at what risk.

## P5 — Forward paper validation
Only after P4 passes:
- Minimum 30-day forward paper trial on live public data.
- Multiple sequential paper trades may occur in one 60-minute cycle; no overlapping position.
- Reconcile actual fees, spread, slippage and realized equity.
- Report every cycle as HIT/MISSED/PARTIAL/FAILED with immutable evidence.
- No strategy is active yet.

## P6 — Restricted live-pilot review
Not authorized. Requires P1–P5 evidence, independent audit, positive out-of-sample edge after conservative costs, account-specific fee/filter verification, kill switch and reconciliation tests, separate explicit user authorization, Spot-only API, withdrawals disabled, IP restriction and hard loss limits.

If the objective cannot be met under the locked risk envelope, report it honestly rather than escalating risk.


## CP-0014: Historical baseline and validity controls
1. 1-day integration smoke: [run 50244630452 PASS](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50244630452), four core pairs full coverage, 24 cycles, 0/24 HIT under both spread scenarios.
2. Active 30-day/30-symbol baseline: [run 50245022114](https://github.com/manish91082-coder/h2x-hourly-double-binance-/actions/runs/50245022114), 720 target cycles; last checked historical download step in progress.
3. Point-in-time universe caveat: current listing status/current 24h volume/current min-notional screen applied retrospectively produces survivorship/current-liquidity bias. Historical/delisted symbol membership is not reconstructed yet.
4. Public 1m OHLCV has no historical bid/ask spread. 2bps and 5bps are sensitivity proxies only. Account fee tier remains unverified.
5. After this in-sample baseline, reconstruct a point-in-time universe, then run chronological untouched holdout and walk-forward testing. Only after that begin forward paper validation.
