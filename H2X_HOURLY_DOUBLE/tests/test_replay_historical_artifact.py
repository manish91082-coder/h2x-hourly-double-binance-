import unittest

from H2X_HOURLY_DOUBLE.replay_historical_artifact import filter_manifest_scope


class HistoricalReplayScopeTests(unittest.TestCase):
    def test_tokenized_gold_excluded_but_frx_is_retained(self):
        manifest={
            "dataset_id":"sample",
            "symbols_valid":["BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT","XAUTUSDT","PAXGUSDT","FRAXUSDT","XRPUSDT"],
            "results":{},
            "quality_gate":"PASS"
        }
        result=filter_manifest_scope(manifest,exclude_symbols=("XAUTUSDT","PAXGUSDT"),source_run_id=100)
        self.assertNotIn("XAUTUSDT",result["symbols_valid"])
        self.assertNotIn("PAXGUSDT",result["symbols_valid"])
        self.assertIn("FRAXUSDT",result["symbols_valid"])
        self.assertEqual(len(result["symbols_valid"]),6)
        self.assertEqual(manifest["symbols_valid"],["BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT","XAUTUSDT","PAXGUSDT","FRAXUSDT","XRPUSDT"])

    def test_required_core_symbols_cannot_be_excluded(self):
        manifest={"dataset_id":"x","symbols_valid":["BTCUSDT","ETHUSDT","BNBUSDT","SOLUSDT"]}
        with self.assertRaisesRegex(ValueError,"cannot exclude required core"):
            filter_manifest_scope(manifest,exclude_symbols=("BTCUSDT",),source_run_id=1)

    def test_scope_fails_if_core_asset_missing(self):
        manifest={"dataset_id":"x","symbols_valid":["BTCUSDT","ETHUSDT","BNBUSDT","XAUTUSDT"]}
        with self.assertRaisesRegex(ValueError,"mandatory core"):
            filter_manifest_scope(manifest,exclude_symbols=("XAUTUSDT",),source_run_id=1)


if __name__=="__main__":
    unittest.main()
