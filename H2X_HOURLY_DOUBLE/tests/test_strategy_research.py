import unittest

from H2X_HOURLY_DOUBLE.strategy_research import (
    StrategyConfig,
    candidate_signal,
    simulate_cycle,
)


def feature_row(symbol,open_ms,**overrides):
    row = {
        "status":"DATA_VALID",
        "symbol":symbol,
        "last_candle_open_time_ms":open_ms,
        "last_candle_close_time_ms":open_ms+59999,
        "last_candle_open":100.0,
        "last_candle_high":100.1,
        "last_candle_low":99.9,
        "last_candle_close":100.05,
        "last_candle_base_volume":100.0,
        "last_candle_quote_volume":10000.0,
        "last_candle_taker_buy_base_volume":60.0,
        "last_candle_taker_buy_quote_volume":6000.0,
        "atr14_usdt":0.20,
        "previous_20m_high":99.9,
        "previous_20m_low":98.0,
        "return_5m_pct":0.30,
        "return_15m_pct":0.50,
        "return_60m_pct":0.80,
        "taker_buy_share_60m":0.60,
        "last_minute_volume_ratio_vs_prior_20":2.0,
        "ema9":100.0,
        "ema21":99.5,
        "ema50":99.0,
        "trend_context":"UP_TREND",
        "spread_mean_bps":1.0,
        "minimum_notional_usdt":5.0,
    }
    row.update(overrides)
    return row


class CandidateSignalTests(unittest.TestCase):
    def test_mean_reversion_recovery(self):
        cfg = StrategyConfig(strategy_id="mean_reversion_v1")
        row = feature_row("BTCUSDT", 1800000000000, return_15m_pct=-0.3, ema9=99.9, ema21=100.5)
        self.assertEqual(candidate_signal(row, cfg)["strategy_id"], cfg.strategy_id)
        self.assertIsNone(candidate_signal(dict(row, return_5m_pct=-0.1), cfg))
        self.assertIsNone(candidate_signal(dict(row, ema21=99.0), cfg))

    def test_volatility_expansion_without_trend_gate(self):
        cfg = StrategyConfig(strategy_id="volatility_expansion_v1")
        row = feature_row("BTCUSDT", 1800000000000, trend_context="DOWN_TREND")
        self.assertEqual(candidate_signal(row, cfg)["strategy_id"], cfg.strategy_id)
        self.assertIsNone(candidate_signal(dict(row, last_minute_volume_ratio_vs_prior_20=1.49), cfg))
        self.assertIsNone(candidate_signal(dict(row, previous_20m_high=101.0), cfg))

    def test_comparative_strategies_reject_invalid_market_data(self):
        for strategy in ("mean_reversion_v1", "volatility_expansion_v1"):
            cfg = StrategyConfig(strategy_id=strategy)
            row = feature_row("BTCUSDT", 1800000000000, return_15m_pct=-0.3, ema9=99.9, ema21=100.5)
            for patch in ({"spread_mean_bps": 6}, {"atr14_usdt": 0}, {"last_candle_close": float("nan")}, {"status": "INVALID"}):
                with self.subTest(strategy=strategy, patch=patch):
                    self.assertIsNone(candidate_signal(dict(row, **patch), cfg))

    def test_unknown_strategy_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "Unregistered research strategy"):
            candidate_signal(feature_row("BTCUSDT", 1_800_000_000_000),
                             StrategyConfig(strategy_id="unknown_research_strategy"))

    def test_strong_momentum_breakout_returns_candidate(self):
        result = candidate_signal(feature_row("BTCUSDT",1_800_000_000_000))
        self.assertIsNotNone(result)
        self.assertEqual(result["side"],"LONG")
        self.assertEqual(result["strategy_id"],"momentum_breakout_v1")

    def test_missing_breakout_does_not_signal(self):
        row = feature_row("BTCUSDT",1_800_000_000_000,last_candle_close=99.8)
        self.assertIsNone(candidate_signal(row))

    def test_wide_spread_does_not_signal(self):
        row = feature_row("BTCUSDT",1_800_000_000_000,spread_mean_bps=10.0)
        self.assertIsNone(candidate_signal(row))

    def test_downtrend_does_not_signal(self):
        row = feature_row("BTCUSDT",1_800_000_000_000,trend_context="DOWN_TREND",ema9=99.0,ema21=99.5,ema50=100.0)
        self.assertIsNone(candidate_signal(row))


class CandidateBacktestTests(unittest.TestCase):
    def test_candidate_entry_uses_next_candle_open(self):
        t0 = 1_800_000_000_000
        signal = feature_row("BTCUSDT",t0,last_candle_close=100.2,last_candle_high=100.2,previous_20m_high=100.0,atr14_usdt=0.03)
        next_bar = feature_row("BTCUSDT",t0+60_000,last_candle_open=100.2,last_candle_high=101.2,last_candle_low=100.1,last_candle_close=101.0,atr14_usdt=0.03)
        result = simulate_cycle([signal,next_bar],cycle_id="test-next-open",cycle_start_utc="2027-01-15T08:00:00Z",starting_equity_usdt=10.0)
        self.assertEqual(result["trades_closed"],1)
        self.assertEqual(result["trades"][0]["entry_time_ms"],t0+60_000)
        self.assertGreater(result["trades"][0]["entry_exec_price"],100.2)

    def test_stop_wins_when_stop_and_target_touch_same_candle(self):
        t0 = 1_800_000_000_000
        signal = feature_row("BTCUSDT",t0,last_candle_close=100.2,last_candle_high=100.2,previous_20m_high=100.0,atr14_usdt=0.03)
        both_hit = feature_row("BTCUSDT",t0+60_000,last_candle_open=100.2,last_candle_high=101.5,last_candle_low=99.0,last_candle_close=100.5,atr14_usdt=0.03)
        result = simulate_cycle([signal,both_hit],cycle_id="test-stop-first",cycle_start_utc="2027-01-15T08:00:00Z",starting_equity_usdt=10.0)
        self.assertEqual(result["trades_closed"],1)
        self.assertEqual(result["trades"][0]["exit_reason"],"STOP")

    def test_requested_cycle_bounds_override_first_record_time(self):
        t0 = 1_800_000_000_000
        signal = feature_row("BTCUSDT",t0,last_candle_close=100.2,last_candle_high=100.2,previous_20m_high=100.0)
        next_bar = feature_row("BTCUSDT",t0+60_000,last_candle_open=100.2,last_candle_high=101.2,last_candle_low=100.1,last_candle_close=101.0)
        result = simulate_cycle([signal,next_bar],cycle_id="outside-cycle",cycle_start_utc="2027-01-15T09:00:00Z",starting_equity_usdt=10.0)
        self.assertEqual(result["trades_closed"],0)
        self.assertEqual(result["status"],"MISSED_NO_QUALIFIED_TRADE")
        self.assertEqual(result["cycle_end_utc"],"2027-01-15T10:00:00Z")

    def test_missing_minute_does_not_create_fictional_next_candle_fill(self):
        t0 = 1_800_000_000_000
        signal = feature_row("BTCUSDT",t0,last_candle_close=100.2,last_candle_high=100.2,previous_20m_high=100.0,atr14_usdt=0.03)
        delayed_bar = feature_row("BTCUSDT",t0+120_000,last_candle_open=100.2,last_candle_high=101.2,last_candle_low=100.1,last_candle_close=101.0,atr14_usdt=0.03)
        result = simulate_cycle([signal,delayed_bar],cycle_id="gap-no-fill",cycle_start_utc="2027-01-15T08:00:00Z",starting_equity_usdt=10.0)
        self.assertEqual(result["trades_closed"],0)
        self.assertEqual(result["status"],"MISSED_NO_QUALIFIED_TRADE")

    def test_duplicate_symbol_candle_is_deduplicated(self):
        t0 = 1_800_000_000_000
        signal = feature_row("BTCUSDT",t0,last_candle_close=99.8,last_candle_high=99.8,previous_20m_high=100.0)
        duplicate = dict(signal)
        duplicate["sampled_at_utc"] = "2027-01-15T08:00:59Z"
        signal["sampled_at_utc"] = "2027-01-15T08:00:10Z"
        next_bar = feature_row("BTCUSDT",t0+60_000,last_candle_open=99.8,last_candle_high=100.0,last_candle_low=99.7,last_candle_close=99.9)
        result = simulate_cycle([signal,duplicate,next_bar],cycle_id="deduplicate",cycle_start_utc="2027-01-15T08:00:00Z",starting_equity_usdt=10.0)
        self.assertEqual(result["trades_closed"],0)

    def test_remaining_risk_headroom_caps_position_loss_at_hard_floor(self):
        t0 = 1_800_000_000_000
        signal = feature_row(
            "BTCUSDT",t0,last_candle_open=10.0,last_candle_high=10.02,
            last_candle_low=9.99,last_candle_close=10.02,
            last_candle_quote_volume=10000.0,previous_20m_high=10.0,
            atr14_usdt=0.01,ema9=10.01,ema21=10.0,ema50=9.99,
            spread_mean_bps=0.0
        )
        stop_bar = feature_row(
            "BTCUSDT",t0+60_000,last_candle_open=10.02,last_candle_high=10.10,
            last_candle_low=9.99,last_candle_close=10.04,atr14_usdt=0.01,
            spread_mean_bps=0.0
        )
        later_bar = feature_row(
            "BTCUSDT",t0+120_000,last_candle_open=10.04,last_candle_high=10.3,
            last_candle_low=10.0,last_candle_close=10.2,atr14_usdt=0.01,
            spread_mean_bps=0.0
        )
        config=StrategyConfig(fee_rate_per_side=0.0,slippage_bps_per_side=0.0)
        hard_floor=10.0-(5.0/10.02*0.015)
        result = simulate_cycle(
            [signal,stop_bar,later_bar],
            cycle_id="daily-stop",
            cycle_start_utc="2027-01-15T08:00:00Z",
            starting_equity_usdt=10.0,
            config=config,
            max_loss_floor_usdt=hard_floor
        )
        self.assertEqual(result["trades_closed"],1)
        self.assertEqual(result["status"],"RISK_STOP")
        self.assertTrue(result["risk_stop_triggered"])
        self.assertGreaterEqual(result["ending_realized_equity_usdt"],hard_floor-1e-8)
        self.assertLessEqual(result["ending_realized_equity_usdt"],hard_floor+1e-8)
        self.assertAlmostEqual(result["trades"][0]["risk_budget_applied_usdt"],5.0/10.02*0.015,places=7)

    def test_no_signal_is_reported_as_missed_cycle(self):
        rows = [feature_row("BTCUSDT",1_800_000_000_000,spread_mean_bps=50.0)]
        result = simulate_cycle(rows,cycle_id="test-no-signal",cycle_start_utc="2027-01-15T08:00:00Z",starting_equity_usdt=10.0)
        self.assertEqual(result["status"],"MISSED_NO_QUALIFIED_TRADE")

    def test_risk_sized_position_below_minimum_is_rejected(self):
        t0 = 1_800_000_000_000
        signal = feature_row("BTCUSDT",t0,last_candle_close=100.2,last_candle_high=100.2,previous_20m_high=100.0)
        next_bar = feature_row("BTCUSDT",t0+60_000,last_candle_open=100.2,atr14_usdt=2.0)
        result = simulate_cycle([signal,next_bar],cycle_id="test-min-notional",cycle_start_utc="2027-01-15T08:00:00Z",starting_equity_usdt=10.0)
        self.assertGreaterEqual(result["unfilled_or_rejected_candidates"],1)

    def test_simulator_never_claims_live_orders(self):
        result = simulate_cycle([],cycle_id="test-safe",cycle_start_utc="2027-01-15T08:00:00Z",starting_equity_usdt=10.0)
        self.assertEqual(result["status"],"PARTIAL")


    def test_entry_spread_does_not_use_future_candle_aggregate(self):
        t0 = 1_800_000_000_000
        signal = feature_row("BTCUSDT", t0, last_candle_close=100.2,
                             previous_20m_high=100.0, atr14_usdt=0.03,
                             spread_mean_bps=1.0)
        bar = feature_row("BTCUSDT", t0+60_000, last_candle_open=100.2,
                          last_candle_high=101.2, last_candle_low=100.1,
                          last_candle_close=101.0, spread_mean_bps=100.0)
        result = simulate_cycle([signal, bar], cycle_id="causal-spread",
                                cycle_start_utc="2027-01-15T08:00:00Z")
        self.assertEqual(result["trades_closed"], 1)
        self.assertAlmostEqual(result["trades"][0]["entry_exec_price"],
                               100.2 * (1 + 1/20000 + 2/10000), places=8)

    def test_gap_below_stop_exits_at_open_not_stop(self):
        t0 = 1_800_000_000_000
        signal = feature_row("BTCUSDT", t0, last_candle_close=100.2,
                             previous_20m_high=100.0, atr14_usdt=0.03)
        entry = feature_row("BTCUSDT", t0+60_000, last_candle_open=100.2,
                            last_candle_high=100.25, last_candle_low=100.19,
                            last_candle_close=100.21)
        gap = feature_row("BTCUSDT", t0+120_000, last_candle_open=98.0,
                          last_candle_high=98.5, last_candle_low=97.5,
                          last_candle_close=98.1)
        result = simulate_cycle([signal, entry, gap], cycle_id="gap-stop",
                                cycle_start_utc="2027-01-15T08:00:00Z")
        self.assertEqual(result["trades_closed"], 1)
        trade = result["trades"][0]
        self.assertEqual(trade["exit_reason"], "STOP")
        self.assertEqual(trade["raw_exit_trigger_price"], 98.0)
        self.assertLess(trade["net_realized_pnl_usdt"], -trade["planned_risk_usdt"])


if __name__ == "__main__":
    unittest.main()
