import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from H2X_HOURLY_DOUBLE.sequential_quote_replay import replay_session


class SequentialQuoteReplayTests(unittest.TestCase):
    def setUp(self):
        start = datetime(2026, 12, 20, tzinfo=timezone.utc)
        end = start + timedelta(minutes=1)
        self.manifest = {
            "session_id": "fixture",
            "universe_symbols": ["PAIR"],
            "session_start_utc": start.isoformat(),
            "paper_cycle": {"cycle_end_utc": end.isoformat()},
            "book_poll_cycles": 7,
            "quote_evidence": {
                "schema_version": 1,
                "timestamp_basis": "collector_wall_clock_request_interval",
                "rows": 6,
                "warmup_rows": 0,
                "expected_non_warmup_rows": 6,
                "exchange_info": {
                    "request_started_utc": start.isoformat(),
                    "received_utc": start.isoformat(),
                    "symbols": [{"symbol": "PAIR", "filters": [
                        {"filterType": "PRICE_FILTER", "minPrice": "0.001", "maxPrice": "10", "tickSize": "0.001"},
                        {"filterType": "LOT_SIZE", "minQty": "0.01", "maxQty": "100", "stepSize": "0.01"},
                        {"filterType": "MIN_NOTIONAL", "minNotional": "1"},
                    ]}],
                },
            },
        }
        self.quotes = []
        for index, (second, bid, ask) in enumerate([
            (1, "0.990", "1.000"), (2, "0.995", "1.000"), (3, "0.999", "1.000"),
            (8, "1.020", "1.030"), (9, "0.990", "1.000"), (10, "0.995", "1.000"),
        ], 2):
            timestamp = (start + timedelta(seconds=second)).isoformat()
            self.quotes.append({
                "symbol": "PAIR", "poll_index": index, "warmup": False,
                "request_started_utc": timestamp, "received_utc": timestamp,
                "bidPrice": bid, "askPrice": ask, "bidQty": "20", "askQty": "20",
            })

    def test_pending_position_blocks_next_signal_and_updates_capital(self):
        report = replay_session(self.manifest, self.quotes, [("PAIR", 4), ("PAIR", 2)])
        self.assertEqual(report["outcomes"], {"MODELED_ROUND_TRIP": 1, "POSITION_OR_ORDER_ACTIVE": 1})
        self.assertEqual(Decimal(report["modeled_ending_equity_usdt"]), Decimal("10.0373984"))

    def test_missing_exit_does_not_imply_unchanged_capital(self):
        report = replay_session(self.manifest, self.quotes, [("PAIR", 2), ("PAIR", 6)])
        self.assertEqual(report["resolved_trade_count"], 1)
        self.assertEqual(report["stopped_reason"], "EXIT_QUOTE_UNAVAILABLE")
        self.assertIsNone(report["modeled_ending_equity_usdt"])

    def test_later_price_cannot_raise_the_buy_limit(self):
        self.quotes[1]["askPrice"] = "1.001"
        report = replay_session(self.manifest, self.quotes, [("PAIR", 2)])
        self.assertEqual(report["outcomes"], {"BUY_LIMIT_NOT_MARKETABLE": 1})
        self.assertEqual(report["modeled_ending_equity_usdt"], "10")

    def test_existing_day_loss_blocks_new_position(self):
        report = replay_session(self.manifest, self.quotes, [("PAIR", 2)],
                                opening_equity="9.9", day_opening_equity="10", prior_peak_equity="10")
        self.assertEqual(report["stopped_reason"], "DAILY_REALIZED_LOSS")
        self.assertEqual(report["resolved_trade_count"], 0)

    def test_adverse_slippage_does_not_improve_net_trade(self):
        base = replay_session(self.manifest, self.quotes, [("PAIR", 2)])
        stressed = replay_session(self.manifest, self.quotes, [("PAIR", 2)], slippage_rate="0.0003")
        self.assertEqual(stressed["resolved_trade_count"], 1)
        self.assertLess(Decimal(stressed["modeled_ending_equity_usdt"]),
                        Decimal(base["modeled_ending_equity_usdt"]))
