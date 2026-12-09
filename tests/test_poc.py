import csv
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from decimal import Decimal

from stc_migration.application.reconciliation import compare
from stc_migration.adapters.translation import ossie


class TestOssieCandidates(unittest.TestCase):
    def test_ossie_candidates(self):
        import yaml

        for model_id in ossie.VIEW_FIELDS:
            obj = yaml.safe_load(ossie.candidate(model_id))
            self.assertEqual(obj["version"], "0.3.0.dev0")
            ossie.validate_candidate(obj)
            self.assertTrue(obj["datasets"][0]["source"].startswith("PG_STC_POC.mart."))
            self.assertTrue(obj["metrics"])
            for metric in obj["metrics"]:
                self.assertEqual(metric["expression"]["dialects"][0]["dialect"], "ANSI_SQL")


class TestReconciliation(unittest.TestCase):
    def _write(self, path, rows):
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["period", "region", "amount", "ratio"])
            writer.writeheader()
            writer.writerows(rows)

    def test_close_numbers(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d) / "a.csv"
            b = Path(d) / "b.csv"
            self._write(
                a,
                [
                    {
                        "period": "2026-01-01",
                        "region": "East",
                        "amount": "100.00",
                        "ratio": "0.50000",
                    }
                ],
            )
            self._write(
                b,
                [
                    {
                        "period": "2026-01-01",
                        "region": "East",
                        "amount": "100.01",
                        "ratio": "0.50001",
                    }
                ],
            )
            self.assertTrue(compare(a, b, ["period", "region"], Decimal("0.02"))["passed"])

    def test_deliberate_mismatch_detected(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d) / "a.csv"
            b = Path(d) / "b.csv"
            self._write(
                a, [{"period": "2026-01-01", "region": "East", "amount": "100", "ratio": "0.5"}]
            )
            self._write(
                b, [{"period": "2026-01-01", "region": "East", "amount": "120", "ratio": "0.5"}]
            )
            result = compare(a, b, ["period", "region"])
            self.assertFalse(result["passed"])
            self.assertEqual(result["mismatch_count"], 1)

    def test_missing_business_key(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d) / "a.csv"
            b = Path(d) / "b.csv"
            self._write(
                a, [{"period": "2026-01-01", "region": "East", "amount": "100", "ratio": "0.5"}]
            )
            self._write(b, [])
            self.assertFalse(compare(a, b, ["period", "region"])["passed"])

    def test_duplicate_key_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d) / "a.csv"
            b = Path(d) / "b.csv"
            rows = [{"period": "2026-01-01", "region": "East", "amount": "100", "ratio": "0.5"}]
            self._write(a, rows * 2)
            self._write(b, rows)
            with self.assertRaisesRegex(ValueError, "Duplicate business key"):
                compare(a, b, ["period", "region"])


if __name__ == "__main__":
    unittest.main()
