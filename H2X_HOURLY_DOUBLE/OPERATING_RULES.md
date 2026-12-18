# H2X Operating Rules and Hard Safety Controls

## A. Objective lock
1. Mission objective: 10 USDT initial reference capital and 2.00× net equity per completed UTC hour.
2. Do not silently weaken, redefine or replace the objective.
3. Calculate target from reconciled start-of-hour equity, not a cherry-picked balance.
4. Measure after commissions, spread and estimated exit/liquidation costs.
5. Only closed realized equity counts; open-position mark-to-market profit does not.
6. Every HIT/MISSED result is immutable once reconciled.
7. A missed hour resets the consecutive-hit streak. No hidden reset, deposit or external capital.

## B. Safety has precedence over target
If the goal conflicts with capital protection, protect the account and record the target as missed. Never:
- Force an entry because an hour is ending.
- Increase leverage to chase the target.
- Use Martingale, grid averaging-down, loss doubling or revenge trading.
- Borrow funds, use margin, cross collateral or derivatives in initial H2X scope.
- Trade an illiquid or unverified token just because its price can move quickly.
- Bypass symbol filters, min notional, tick size, step size or account restrictions.
- Hide fees, spread, partial fills, rejected orders, failed requests or drawdown.
- Claim "verified profitable" from a backtest or green CI badge alone.

## C. Initial market constraints
- Initial research instrument: Binance Spot only.
- Initial watchlist: BTCUSDT, ETHUSDT, BNBUSDT, SOLUSDT. This is not a recommendation to trade.
- Use current exchange metadata and account-specific fee tier, not hard-coded historical assumptions.
- Official Binance fee page observed 2026-12-18: regular-user Spot fee 0.10% maker / 0.10% taker; published BNB-discount column 0.075% / 0.075% for eligible users. Verify actual account eligibility.
- One earlier BTCUSDT exchangeInfo snapshot showed minimum notional 5 USDT. This is pair-specific and time-sensitive; query current filters per symbol and before any future order.
- Timestamp, validate and check freshness of all market data.

## D. Proposed future risk envelope
These are conservative engineering ceilings for research and any later review. They do not prove that the 2× objective is compatible with the limits.
- Maximum planned loss per trade: 0.25% of start-of-hour equity, including estimated fees and slippage.
- Maximum daily realized loss: 1.0% of start-of-day equity.
- Maximum peak-to-trough drawdown: 3.0%; stop new entries and require review if breached.
- Maximum one concurrent position.
- Maximum position notional: 50% of reconciled equity.
- No adding to a losing position and no widening stops after entry.
- Reject if exchange min notional makes the planned risk budget impossible.
- Reject when costs consume forecast edge or execution quality is uncertain.

If these constraints make trading impossible at 10 USDT, the correct response is NO TRADE, not relaxing the rules.

## E. Data and model governance
- Fail closed on stale, missing, malformed, out-of-order or conflicting inputs.
- No look-ahead bias. A signal using candle close cannot fill at that same close without a defensible mechanism.
- Keep raw data, normalized data, features, predictions, decisions, simulated fills and realized results separate and versioned.
- AI/LLM output cannot directly submit orders. It must pass typed validation and deterministic controls.
- No online self-modification of a live strategy. Changes require a versioned experiment, independent tests and promotion review.
- No-trade is valid and often mandatory.

## F. Credentials and deployment
- Initial phase uses public endpoints only and needs no Binance API key.
- Never put exchange secrets in source files, Git history, workflow YAML, Actions logs or chat.
- Any future live pilot requires Spot-only key, withdrawals disabled, IP restriction and approved secret storage.
- No live order or funds movement is enabled by this bootstrap. Separate safety review and explicit user authorization remain required.


## I. Historical backtest validity
- Current listing status, current 24h turnover rank and current min-notional filters applied retrospectively create survivorship/current-liquidity selection bias.
- Any retrospective current-universe report must disclose this bias; it cannot be described as point-in-time universe validation.
- Public 1-minute kline OHLCV lacks historical bid/ask spread. Fixed 2/5bps cost scenarios are sensitivities, not observed historical spreads.
- Default 0.10% fee per side is not an account-specific fee verification.
- Historical in-sample metrics do not establish edge; untouched holdout, walk-forward and forward paper validation remain mandatory.
