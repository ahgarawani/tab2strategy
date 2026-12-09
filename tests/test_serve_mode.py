"""Each workbook's models can be loaded into Strategy or queried live."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tab2strategy.interfaces import mosaic_models

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/requests/requests.twb"
SETTINGS = {"STRATEGY_WAREHOUSE_DATASOURCE_ID": "A" * 32}


def preview(root, **options):
    return mosaic_models.preview(root, SOURCE, name="req", settings=SETTINGS, **options)


class ServeModeTests(unittest.TestCase):
    def test_default_is_in_memory_and_live_is_passed_to_the_worker(self):
        with TemporaryDirectory() as tmp:
            (entry,) = preview(tmp)["tables"]
            self.assertEqual(entry["serve_mode"], "in_memory")
            result = preview(tmp, serve_mode="connect_live")
            (entry,) = result["tables"]
            self.assertEqual(entry["serve_mode"], "connect_live")
            ((_, commands),) = mosaic_models.steps(result, SOURCE)
            worker, arguments = commands[0]
            self.assertEqual(worker, "onboard_mosaic_table")
            self.assertEqual(arguments[-2:], ["--serve-mode", "connect_live"])
            self.assertTrue(
                any("Served live" in line for line in mosaic_models.preview_lines(result))
            )

    def test_a_started_model_keeps_its_mode(self):
        with TemporaryDirectory() as tmp:
            table = preview(tmp)["tables"][0]["table"]
            folder = Path(tmp) / "outputs/mosaic/req_onboarding" / table
            folder.mkdir(parents=True)
            (folder / "plan.json").write_text(json.dumps({"serve_mode": "in_memory"}))
            (entry,) = preview(tmp)["tables"]
            self.assertEqual(entry["serve_mode"], "in_memory")
            (entry,) = preview(tmp, serve_mode="connect_live")["tables"]
            self.assertIn("started in-memory", entry["problem"])

    def test_the_default_plan_is_unchanged(self):
        # Models already started in memory must keep their plan fingerprint.
        from tab2strategy.adapters.tableau.workbook_xml import parse_workbook
        from tab2strategy.adapters.workers.onboard_mosaic_table import make_plan
        from tab2strategy.domain.workbook import normalize

        workbook = normalize(parse_workbook(SOURCE))
        table = next(s.table for s in workbook.sources if s.table)
        args = (workbook, table, "A" * 32, "B" * 32, "tab2strategy", "Req")
        self.assertEqual(make_plan(*args), make_plan(*args, "in_memory"))
        self.assertEqual(make_plan(*args)["serve_mode"], "in_memory")
        self.assertNotEqual(
            make_plan(*args)["plan_sha256"], make_plan(*args, "connect_live")["plan_sha256"]
        )


if __name__ == "__main__":
    unittest.main()
