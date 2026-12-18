# H2X comparative research preregistration — CP-0024

Status: hypotheses only; not validated trading strategies. Corrected baseline run 50360295293 is in progress at registration.

## Fixed comparison hypotheses

- momentum_breakout_v1: existing control, unchanged.
- mean_reversion_v1: long-only recovery after negative 15-minute return, positive 5-minute return, close below EMA21 but above EMA9; evaluate whether recovery exceeds costs.
- volatility_expansion_v1: long-only close above previous 20-minute high, elevated last-minute volume, positive short-term return; evaluate independently of trend filter.

Before execution, freeze exact numerical thresholds, code commit, universe, dataset hash and all execution assumptions. Do not select thresholds using holdout results. Existing 720-hour dataset is development evidence only.

## Evaluation gates

Use identical initial equity, fees, spread sensitivities, slippage, risk limits and chronological boundaries across hypotheses. Report all variants including failures, no-trade cycles, net returns, drawdown, costs, trade counts and hourly doubling hits. No lookahead, no future universe eligibility claims. Fresh chronological holdout must be acquired after parameter freeze; report uncertainty and multiple-testing limitations. No live orders, private API access, paid resources or other project changes. No claim of profitability or hourly doubling without evidence.
