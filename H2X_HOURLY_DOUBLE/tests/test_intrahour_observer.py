import gzip
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from H2X_HOURLY_DOUBLE import intrahour_observer as observer

from H2X_HOURLY_DOUBLE.intrahour_observer import (
    calculate_features,
    expected_book_poll_cycles,
    select_universe,
)


def meta(symbol, base, quote="USDT", status="TRADING", spot=True, min_notional="5", min_qty="0.0001"):
    return {
        "symbol": symbol,
        "baseAsset": base,
        "quoteAsset": quote,
        "status": status,
        "isSpotTradingAllowed": spot,
        "filters": [
            {"filterType": "NOTIONAL", "minNotional": min_notional},
            {"filterType": "LOT_SIZE", "minQty": min_qty, "stepSize": min_qty},
        ],
    }


def ticker(symbol, volume, price="10"):
    return {"symbol": symbol, "quoteVolume": str(volume), "lastPrice": str(price)}


class IntrahourObserverTests(unittest.TestCase):
    def test_session_persists_receipt_times_sizes_and_exchange_filters(self):
        symbol = "BTCUSDT"
        exchange_rows = [meta(pair, pair.removesuffix("USDT")) for pair in observer.CORE_SYMBOLS]
        book = {
            "symbol": symbol, "bidPrice": "10.00", "askPrice": "10.01",
            "bidQty": "1.000", "askQty": "2.000",
        }
        now = 0

        def sleep(seconds):
            nonlocal now
            now += seconds

        clock = SimpleNamespace(monotonic=lambda: now, sleep=sleep)
        with (
            TemporaryDirectory() as root,
            patch.object(observer, "time", clock),
            patch.object(observer, "request_json", side_effect=[
                {"symbols": exchange_rows}, [ticker(pair, 1_000_000) for pair in observer.CORE_SYMBOLS],
                {"serverTime": 0}, {"serverTime": 0},
            ]),
            patch.object(observer, "_fetch_book_tickers", return_value={symbol: book}),
            patch.object(observer, "_fetch_symbol_features", side_effect=ValueError("no candles")),
        ):
            manifest = observer.run_session(duration_seconds=2, poll_interval_seconds=1, output_root=root)
            evidence = manifest["quote_evidence"]
            with gzip.open(Path(evidence["path"]), "rt", encoding="utf-8") as handle:
                rows = [json.loads(line) for line in handle]

        self.assertEqual(evidence["exchange_info"]["symbols"], exchange_rows)
        self.assertEqual(evidence["rows"], 2)
        self.assertEqual(evidence["expected_non_warmup_rows"], 4)
        self.assertEqual([row["warmup"] for row in rows], [True, False])
        self.assertEqual([row["poll_index"] for row in rows], [1, 2])
        self.assertEqual(rows[1]["askQty"], "2.000")
        self.assertLessEqual(rows[1]["request_started_utc"], rows[1]["received_utc"])
        self.assertEqual(manifest["orders_placed"], 0)

    def test_quote_evidence_rejects_bad_sizes_and_crossed_quotes(self):
        now = datetime.now(timezone.utc)
        book = {"symbol": "BTCUSDT", "bidPrice": "10", "askPrice": "11", "bidQty": "1", "askQty": "1"}
        for invalid in ({"askQty": "NaN"}, {"bidQty": "0"}, {"bidPrice": "12"}, {"symbol": "ETHUSDT"}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                observer._quote_evidence({**book, **invalid}, "BTCUSDT", now, now, 1, warmup=False)

    def test_universe_keeps_core_pairs_and_ranks_liquid_usdt_pairs(self):
        symbols = [
            meta("BTCUSDT", "BTC"),
            meta("ETHUSDT", "ETH"),
            meta("BNBUSDT", "BNB"),
            meta("SOLUSDT", "SOL"),
            meta("XRPUSDT", "XRP"),
            meta("USDCUSDT", "USDC"),
            meta("RLUSDUSDT", "RLUSD"),
            meta("RWUSDUSDT", "RWUSD"),
            meta("UUSDT", "U"),
            meta("NVDABUSDT", "NVDAB"),
            meta("SOXLBUSDT", "SOXLB"),
            meta("SNDKBUSDT", "SNDKB"),
            meta("XAUTUSDT", "XAUT"),
            meta("PAXGUSDT", "PAXG"),
            meta("FAKEUSDT", "FAKE", status="HALT"),
            meta("HIGHMINUSDT", "HIGHMIN", min_notional="25"),
            meta("NOUSDT", "NO", quote="BTC"),
            meta("STEPFLOORUSDT", "STEPFLOOR", min_qty="2"),
        ]
        tickers = [
            ticker("BTCUSDT", 1_000_000_000),
            ticker("ETHUSDT", 500_000_000),
            ticker("BNBUSDT", 50_000_000),
            ticker("SOLUSDT", 100_000_000),
            ticker("XRPUSDT", 10_000_000),
            ticker("USDCUSDT", 900_000_000),
            ticker("RLUSDUSDT", 900_000_000),
            ticker("RWUSDUSDT", 900_000_000),
            ticker("UUSDT", 900_000_000),
            ticker("NVDABUSDT", 900_000_000),
            ticker("SOXLBUSDT", 900_000_000),
            ticker("SNDKBUSDT", 900_000_000),
            ticker("XAUTUSDT", 900_000_000),
            ticker("PAXGUSDT", 900_000_000),
            ticker("FAKEUSDT", 900_000_000),
            ticker("HIGHMINUSDT", 900_000_000),
            ticker("STEPFLOORUSDT", 900_000_000, price="10"),
        ]
        selected = select_universe(
            {"symbols": symbols}, tickers, max_symbols=5, min_quote_volume_usdt=1_000_000
        )
        names = [x["symbol"] for x in selected]
        self.assertEqual(names[:4], ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"])
        self.assertEqual(names[4], "XRPUSDT")
        for excluded in ("USDCUSDT", "RLUSDUSDT", "RWUSDUSDT", "UUSDT",
                         "NVDABUSDT", "SOXLBUSDT", "SNDKBUSDT", "XAUTUSDT",
                         "PAXGUSDT", "FAKEUSDT",
                         "HIGHMINUSDT", "STEPFLOORUSDT"):
            self.assertNotIn(excluded, names)

    def test_expected_book_poll_cycles_excludes_end_boundary(self):
        self.assertEqual(expected_book_poll_cycles(60, 5), 12)
        self.assertEqual(expected_book_poll_cycles(3600, 5), 720)

    def test_universe_fails_if_core_pair_not_eligible(self):
        with self.assertRaisesRegex(ValueError, "Core watchlist"):
            select_universe(
                {"symbols": [meta("BTCUSDT", "BTC")]},
                [ticker("BTCUSDT", 1_000_000)],
            )

    def test_feature_metrics_are_finite_and_context_is_descriptive(self):
        candles = []
        raw = []
        first = 1_800_000_000_000
        price = 100.0
        for i in range(60):
            open_price = price
            close_price = 100.0 + i * 0.05
            candles.append({
                "open_time_ms": first + i * 60_000,
                "close_time_ms": first + i * 60_000 + 59_999,
                "open": open_price,
                "high": max(open_price, close_price) + 0.02,
                "low": min(open_price, close_price) - 0.02,
                "close": close_price,
                "base_volume": 100.0,
                "quote_volume": 10_000.0 if i == 59 else 1_000.0,
            })
            raw.append([first + i * 60_000, str(open_price), str(max(open_price, close_price)+0.02),
                        str(min(open_price, close_price)-0.02), str(close_price), "100",
                        first + i*60_000+59_999, "10000" if i==59 else "1000",
                        100, "60", "6000" if i==59 else "600", "0"])
            price = close_price
        features = calculate_features(candles, raw, spread_bps_observed=1.0)
        self.assertEqual(features["closed_1m_candles_used"], 60)
        self.assertEqual(features["last_candle_open_time_ms"], first + 59 * 60_000)
        self.assertGreater(features["last_candle_high"], 0)
        self.assertGreater(features["last_candle_low"], 0)
        self.assertGreater(features["atr14_usdt"], 0)
        self.assertGreater(features["previous_20m_high"], 0)
        self.assertGreater(features["return_15m_pct"], 0)
        self.assertGreater(features["realized_volatility_60m_pct"], 0)
        self.assertGreater(features["last_minute_volume_ratio_vs_prior_20"], 1.0)
        self.assertFalse(features["context_is_validated_trade_signal"])
        self.assertIn(features["market_context"], ("MOMENTUM_LONG_CONTEXT", "NO_CLEAR_CONTEXT"))

    def test_feature_builder_rejects_wrong_candle_count(self):
        with self.assertRaisesRegex(ValueError, "exactly 60"):
            calculate_features([], [], spread_bps_observed=1.0)


if __name__ == "__main__":
    unittest.main()
