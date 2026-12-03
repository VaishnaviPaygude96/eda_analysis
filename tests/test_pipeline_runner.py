"""Regression tests for the one-command pipeline's input preflight and config."""
import json
import tempfile
import unittest
from pathlib import Path

from scripts.pipeline_runner import check_input, resolve, safe_console_text, ROOT


class PipelineRunnerTests(unittest.TestCase):
    def test_default_config_has_required_pipeline_stages(self):
        config_path = ROOT / "config" / "pipeline.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertEqual(config["paths"]["raw_csv"], "data/raw/ecommerce-transactions-raw.csv")
        self.assertTrue(config["pipeline"]["run_regression_tests"])
        self.assertTrue(config["pipeline"]["execute_notebook"])
        self.assertGreater(config["pipeline"]["chunksize"], 0)

    def test_input_preflight_accepts_required_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "valid.csv"
            source.write_text(
                "transaction_id,user_id,product_price,final_price,transaction_date,return_flag\n"
                "TX-1,100,50,45,2024-01-01,0\n",
                encoding="utf-8",
            )
            info = check_input(source)
            self.assertEqual(info["column_count"], 6)
            self.assertTrue(info["required_columns_present"])
            self.assertGreater(info["size_bytes"], 0)

    def test_input_preflight_rejects_missing_required_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "invalid.csv"
            source.write_text("transaction_id,user_id,product_price\nTX-1,100,50\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Missing required columns"):
                check_input(source)

    def test_legacy_windows_console_escapes_unrepresentable_unicode(self):
        rendered = safe_console_text("Estimated impact: ₹1,25,000", encoding="cp1252")
        self.assertEqual(rendered, r"Estimated impact: \u20b91,25,000")

    def test_relative_paths_resolve_from_repository_root(self):
        self.assertEqual(resolve(ROOT, "config/pipeline.json"), ROOT / "config" / "pipeline.json")


if __name__ == "__main__":
    unittest.main()
