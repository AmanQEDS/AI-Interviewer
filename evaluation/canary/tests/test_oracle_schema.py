import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from evaluation.canary.run_qwen_canary import load_fixture


class OracleSchemaTests(unittest.TestCase):
    def test_official_oracle_is_exact_and_valid(self):
        oracle = load_fixture()
        self.assertEqual(oracle["target"], "Qwen/Qwen2.5-1.5B")
        self.assertEqual(oracle["revision"], "8faed761d45a263340a0528343f099c05c9a4323")
        self.assertEqual(oracle["request"]["output_tokens"], 4)
        self.assertEqual(oracle["request"]["prompt_ids"],
                         [4418, 1493, 8388, 504, 279, 7236, 3054, 323, 3060, 279, 15444, 304, 279, 1852, 3561, 624])
        self.assertEqual(oracle["expected_token_ids"], [16, 13, 220, 16])

    def test_changed_revision_is_rejected(self):
        oracle = load_fixture()
        oracle["revision"] = "main"
        with TemporaryDirectory() as directory:
            target = Path(directory) / "oracle.json"
            target.write_text(json.dumps(oracle), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_fixture(target)


if __name__ == "__main__":
    unittest.main()
