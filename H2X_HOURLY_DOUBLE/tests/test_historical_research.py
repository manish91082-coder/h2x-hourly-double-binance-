import unittest

from H2X_HOURLY_DOUBLE.historical_data import aligned_cycle_end_ms, normalize_klines
from H2X_HOURLY_DOUBLE.historical_backtest import _metrics, build_feature_row


class HistoricalDataTests(unittest.TestCase):
    def make_kline(self, open_ms, price=100.0):
        return [open_ms,str(price),str(price+0.2),str(price-0.2),str(price+0.1),
                "10",open_ms+59999,"1000","100","6","600","0"]

    def test_historical_dataset_end_aligns_to_last_schedule_slot(self):
        # 07:10 UTC -> most recent 22-minute boundary is 07:22 UTC.
        server_ms = 1_800_000_000_000
        result = aligned_cycle_end_ms(server_ms,22)
        from datetime import datetime,timezone
        self.assertEqual(datetime.fromtimestamp(result/1000,timezone.utc).isoformat(),"2027-01-15T07:22:00+00:00")

    def test_historical_dataset_boundary_moves_back_before_minute_22(self):
        from datetime import datetime,timezone
        server_ms = 1_800_000_000_000 - (7*60*60*1000) + (10*60*1000)
        result = aligned_cycle_end_ms(server_ms,22)
        self.assertEqual(datetime.fromtimestamp(result/1000,timezone.utc).isoformat(),"2027-01-15T00:22:00+00:00")

    def test_normalize_exact_full_minute_grid(self):
        start=1_800_000_000_000
        rows=[self.make_kline(start+i*60000) for i in range(3)]
        normalized=normalize_klines(rows,start_time_ms=start,end_time_ms=start+180000,require_full_coverage=True)
        self.assertEqual(len(normalized),3)
        self.assertEqual(normalized[0]["taker_buy_quote_volume"],600.0)

    def test_normalize_rejects_missing_minute(self):
        start=1_800_000_000_000
        rows=[self.make_kline(start),self.make_kline(start+120000)]
        with self.assertRaisesRegex(ValueError,"gap"):
            normalize_klines(rows,start_time_ms=start,end_time_ms=start+180000,require_full_coverage=False)

    def test_normalize_rejects_duplicate_minute(self):
        start=1_800_000_000_000
        rows=[self.make_kline(start),self.make_kline(start)]
        with self.assertRaisesRegex(ValueError,"duplicate"):
            normalize_klines(rows,start_time_ms=start,end_time_ms=start+60000,require_full_coverage=False)

    def test_normalize_requires_expected_coverage_when_requested(self):
        start=1_800_000_000_000
        with self.assertRaisesRegex(ValueError,"full coverage"):
            normalize_klines([self.make_kline(start)],start_time_ms=start,end_time_ms=start+120000,require_full_coverage=True)

    def test_cycle_miss_streak_metric_counts_consecutive_non_hits(self):
        cycles = [
            {"status":"HIT","ending_realized_equity_usdt":20.0},
            {"status":"MISSED","ending_realized_equity_usdt":19.8},
            {"status":"MISSED_NO_QUALIFIED_TRADE","ending_realized_equity_usdt":19.8},
            {"status":"HIT","ending_realized_equity_usdt":39.6},
        ]
        result = _metrics(cycles,10.0)
        self.assertEqual(result["cycles_missed"],2)
        self.assertEqual(result["max_consecutive_non_hit_cycles"],2)
        self.assertEqual(result["max_consecutive_cycle_hits"],1)

    def test_feature_row_needs_sixty_candles(self):
        start=1_800_000_000_000
        candles=[{"open_time_ms":start+i*60000,"close_time_ms":start+i*60000+59999,
                  "open":100+i*.01,"high":100.2+i*.01,"low":99.9+i*.01,"close":100.1+i*.01,
                  "base_volume":10,"quote_volume":1000,"taker_buy_base_volume":6,"taker_buy_quote_volume":600}
                 for i in range(59)]
        with self.assertRaisesRegex(ValueError,"complete 60-candle"):
            build_feature_row("BTCUSDT",candles,58,minimum_notional_usdt=5,spread_assumption_bps=5)

    def test_feature_row_is_based_only_on_closed_window_at_index(self):
        start=1_800_000_000_000
        candles=[{"open_time_ms":start+i*60000,"close_time_ms":start+i*60000+59999,
                  "open":100+i*.01,"high":100.2+i*.01,"low":99.9+i*.01,"close":100.1+i*.01,
                  "base_volume":10,"quote_volume":1000,"taker_buy_base_volume":6,"taker_buy_quote_volume":600}
                 for i in range(62)]
        feature=build_feature_row("BTCUSDT",candles,59,minimum_notional_usdt=5,spread_assumption_bps=5)
        self.assertEqual(feature["last_candle_open_time_ms"],start+59*60000)
        self.assertEqual(feature["closed_1m_candles_used"],60)
        candles[60]["close"]=9999
        self.assertEqual(feature["last_candle_close"],candles[59]["close"])
        self.assertEqual(feature["spread_assumption_source"],"FIXED_SENSITIVITY_PROXY_NOT_HISTORICAL_ORDER_BOOK_DATA")


if __name__=="__main__":
    unittest.main()
