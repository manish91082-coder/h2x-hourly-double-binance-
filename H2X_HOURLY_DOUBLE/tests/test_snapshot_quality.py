import unittest

from H2X_HOURLY_DOUBLE.validate_market_snapshot import validate_snapshot


def valid_snapshot():
    first_open = 1_797_567_060_000
    last_close = first_open + 60 * 60_000 - 1
    server_time = last_close + 30_000
    results = []
    for symbol in ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"):
        results.append({
            "symbol": symbol,
            "status": "DATA_VALID",
            "spot_trading_allowed": True,
            "closed_1m_candles_used": 60,
            "first_candle_open_time_ms": first_open,
            "last_candle_close_time_ms": last_close,
            "spread_bps": 1.25,
            "minimum_notional_usdt": 5.0,
        })
    # Keep collection time safely within the accepted server-time drift window.
    from datetime import datetime, timezone
    collected = datetime.fromtimestamp((server_time + 5_000) / 1000, tz=timezone.utc).isoformat()
    return {
        "schema_version": "1.0",
        "project": "H2X_HOURLY_DOUBLE",
        "mode": "PUBLIC_MARKET_DATA_ONLY",
        "orders_placed": 0,
        "private_account_access": False,
        "collected_at_utc": collected,
        "binance_server_time_ms": server_time,
        "symbols_requested": ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"],
        "symbols_valid": 4,
        "snapshot_status": "DATA_VALID",
        "results": results,
    }


class SnapshotQualityGateTests(unittest.TestCase):
    def test_complete_snapshot_passes(self):
        result = validate_snapshot(valid_snapshot())
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["symbols_valid"], 4)
        self.assertEqual(result["closed_1m_candles_per_symbol"], 60)

    def test_partial_snapshot_fails(self):
        snapshot = valid_snapshot()
        snapshot["snapshot_status"] = "PARTIAL"
        snapshot["symbols_valid"] = 3
        snapshot["results"][3]["status"] = "DATA_REJECTED"
        with self.assertRaisesRegex(ValueError, "not DATA_VALID"):
            validate_snapshot(snapshot)

    def test_missing_symbol_fails(self):
        snapshot = valid_snapshot()
        snapshot["results"].pop()
        with self.assertRaisesRegex(ValueError, "exactly four"):
            validate_snapshot(snapshot)

    def test_duplicate_symbol_fails(self):
        snapshot = valid_snapshot()
        snapshot["results"][-1]["symbol"] = "BTCUSDT"
        with self.assertRaisesRegex(ValueError, "duplicate"):
            validate_snapshot(snapshot)

    def test_wrong_candle_count_fails(self):
        snapshot = valid_snapshot()
        snapshot["results"][0]["closed_1m_candles_used"] = 59
        with self.assertRaisesRegex(ValueError, "exactly 60"):
            validate_snapshot(snapshot)

    def test_candle_gap_fails(self):
        snapshot = valid_snapshot()
        snapshot["results"][0]["last_candle_close_time_ms"] -= 60_000
        with self.assertRaisesRegex(ValueError, "not exactly 60 contiguous"):
            validate_snapshot(snapshot)

    def test_private_account_access_fails(self):
        snapshot = valid_snapshot()
        snapshot["private_account_access"] = True
        with self.assertRaisesRegex(ValueError, "must be false"):
            validate_snapshot(snapshot)

    def test_nonzero_orders_fail(self):
        snapshot = valid_snapshot()
        snapshot["orders_placed"] = 1
        with self.assertRaisesRegex(ValueError, "exactly zero"):
            validate_snapshot(snapshot)

    def test_off_grid_candle_fails(self):
        snapshot = valid_snapshot()
        snapshot["results"][0]["first_candle_open_time_ms"] += 1
        with self.assertRaisesRegex(ValueError, "off the UTC minute grid"):
            validate_snapshot(snapshot)


if __name__ == "__main__":
    unittest.main()
