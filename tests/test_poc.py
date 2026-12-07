import csv
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stc_migration.interfaces import platform_cli as cli
from stc_migration.adapters.translation import ossie


class TestRepresentativeCatalog(unittest.TestCase):
    def test_catalog_scope(self):
        c = cli.catalog()
        self.assertEqual(len(c["pilots"]), 3)
        self.assertEqual(sum(p["worksheets"] for p in c["pilots"]), 63)
        self.assertEqual(sum(len(p["dashboards"]) for p in c["pilots"]), 4)
        self.assertEqual(
            sum(sum(len(d["visualizations"]) for d in p["dashboards"]) for p in c["pilots"]), 29
        )
        self.assertEqual(set(cli.QUERY_MAP), {p["id"] for p in c["pilots"]})
        self.assertEqual(set(cli.KEYS), set(cli.QUERY_MAP))
        for p in c["pilots"]:
            self.assertTrue(p["postgres_sources"])
            self.assertTrue(p["calculated_fields"])

    def test_ossie_candidates(self):
        import yaml

        for p in cli.catalog()["pilots"]:
            obj = yaml.safe_load(ossie.candidate(p["id"]))
            self.assertEqual(obj["version"], "0.3.0.dev0")
            model = obj
            ossie.validate_candidate(obj)
            self.assertTrue(model["datasets"][0]["source"].startswith("PG_STC_POC.mart."))
            self.assertTrue(model["metrics"])
            for metric in model["metrics"]:
                self.assertEqual(metric["expression"]["dialects"][0]["dialect"], "ANSI_SQL")

    def test_warehouse_queries_are_read_only(self):
        for query in cli.QUERY_MAP.values():
            self.assertTrue(query.lstrip().upper().startswith("SELECT"))
            self.assertNotIn("DROP ", query.upper())

    def test_inventory_does_not_claim_real_publish(self):
        with tempfile.TemporaryDirectory() as d:
            prev = cli.OUT
            cli.OUT = Path(d)
            try:
                out = cli.inventory()
                self.assertTrue(
                    all(
                        p["source_workbook_status"] == "AUTHOR_IN_REAL_TABLEAU"
                        for p in out["pilots"]
                    )
                )
                self.assertGreater(len(out["review_queue"]), 3)
                self.assertTrue((Path(d) / "pilot_readiness.json").exists())
            finally:
                cli.OUT = prev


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
            self.assertTrue(cli.compare(a, b, ["period", "region"], cli.Decimal("0.02"))["passed"])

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
            result = cli.compare(a, b, ["period", "region"])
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
            self.assertFalse(cli.compare(a, b, ["period", "region"])["passed"])

    def test_duplicate_key_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            a = Path(d) / "a.csv"
            b = Path(d) / "b.csv"
            rows = [{"period": "2026-01-01", "region": "East", "amount": "100", "ratio": "0.5"}]
            self._write(a, rows * 2)
            self._write(b, rows)
            with self.assertRaisesRegex(ValueError, "Duplicate business key"):
                cli.compare(a, b, ["period", "region"])


if __name__ == "__main__":
    unittest.main()
