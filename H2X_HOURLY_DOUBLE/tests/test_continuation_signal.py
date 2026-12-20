import unittest
from datetime import datetime, timedelta, timezone

from H2X_HOURLY_DOUBLE.continuation_signal import propose_signal_keys


class ContinuationSignalTests(unittest.TestCase):
    def test_first_complete_panel_is_selected_with_no_future_quote_dependency(self):
        start = datetime(2026, 12, 20, tzinfo=timezone.utc)
        filters = [
            {"filterType": "PRICE_FILTER", "minPrice": "0.01", "maxPrice": "10", "tickSize": "0.01"},
            {"filterType": "LOT_SIZE", "minQty": "0.01", "maxQty": "100", "stepSize": "0.01"},
            {"filterType": "MIN_NOTIONAL", "minNotional": "1"},
        ]
        manifest = {
            "universe_symbols": ["A", "B"],
            "session_start_utc": start.isoformat(),
            "paper_cycle": {"cycle_end_utc": (start + timedelta(minutes=3)).isoformat()},
            "book_poll_cycles": 4,
            "quote_evidence": {
                "schema_version": 1,
                "timestamp_basis": "collector_wall_clock_request_interval",
                "rows": 6, "warmup_rows": 0, "expected_non_warmup_rows": 6,
                "exchange_info": {
                    "request_started_utc": start.isoformat(), "received_utc": start.isoformat(),
                    "symbols": [{"symbol": symbol, "filters": filters} for symbol in ("A", "B")],
                },
            },
        }
        quotes = []
        for poll, second, prices in (
            (2, 1, [("0.99", "1.00"), ("0.99", "1.00")]),
            (3, 61, [("1.19", "1.20"), ("1.01", "1.02")]),
            (4, 62, [("0.49", "0.50"), ("1.99", "2.00")]),
        ):
            time = (start + timedelta(seconds=second)).isoformat()
            quotes.extend({
                "symbol": symbol, "poll_index": poll, "warmup": False,
                "request_started_utc": time, "received_utc": time,
                "bidPrice": bid, "askPrice": ask, "bidQty": "100", "askQty": "100",
            } for symbol, (bid, ask) in zip(("A", "B"), prices))
        self.assertEqual(propose_signal_keys(manifest, quotes), [("A", 3)])
        self.assertEqual(propose_signal_keys(manifest, list(reversed(quotes))), [("A", 3)])
