"""./migrate models: an offline preview of the Mosaic models a workbook needs."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase

from tab2strategy.adapters.workers.onboard_mosaic_table import make_plan
from tab2strategy.interfaces import mosaic_models

ROOT = Path(__file__).resolve().parents[1]
REQUESTS = ROOT / "examples/requests/requests.twb"
TABLE = "migration_contract.nyc311_100"
SETTINGS = {"STRATEGY_WAREHOUSE_DATASOURCE_ID": "A" * 32, "PGDATABASE": "tab2strategy"}


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


class MosaicModelsPreviewTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def preview(self, **options):
        return mosaic_models.preview(self.root, REQUESTS, settings=SETTINGS, **options)

    def test_preview_lists_the_model_its_metrics_and_groups(self):
        result = self.preview()
        self.assertEqual(result["name"], "requests")
        (entry,) = result["tables"]
        self.assertEqual((entry["table"], entry["state"], entry["problem"]), (TABLE, "new", None))
        self.assertEqual(entry["groups"][0], "agency")
        self.assertEqual(len(entry["groups"]), 2)
        self.assertEqual(
            [(m["name"], m["rule"]) for m in entry["metrics"]], [("Requests", "count")]
        )
        lines = "\n".join(mosaic_models.preview_lines(result))
        self.assertIn("nothing was created", lines)

    def test_columns_with_empty_values_are_not_used_for_comparing(self):
        result = self.preview(warehouse=lambda table, column: 5 if column == "agency" else 0)
        (entry,) = result["tables"]
        self.assertNotIn("agency", entry["groups"])
        self.assertEqual(len(entry["groups"]), 2)
        self.assertIn("agency", entry["notes"][0])

    def test_unreachable_warehouse_is_reported_not_fatal(self):
        def down(table, column):
            raise OSError("connection refused")

        result = self.preview(warehouse=down)
        self.assertFalse(result["warehouse_checked"])
        self.assertEqual(len(result["tables"][0]["groups"]), 2)

    def test_apply_steps_follow_the_records(self):
        result = self.preview()
        ((entry, commands),) = mosaic_models.steps(result, REQUESTS)
        self.assertEqual(
            [name for name, _ in commands], ["onboard_mosaic_table", "migrate_onboarded_metrics"]
        )
        self.assertEqual(commands[1][1].count("--group"), 2)
        # A model already created: only the metrics remain.
        write(
            self.root / "outputs/mosaic/requests_onboarding" / TABLE / "deployment.json",
            {"published": True},
        )
        result = self.preview()
        self.assertEqual(result["tables"][0]["state"], "model created")
        ((_, commands),) = mosaic_models.steps(result, REQUESTS)
        self.assertEqual([name for name, _ in commands], ["migrate_onboarded_metrics"])
        # Checked: nothing to do.
        write(
            self.root / "outputs/mosaic/requests" / TABLE / "deployment.json",
            {"published": True, "reconciliation_passed": True},
        )
        self.assertEqual(list(mosaic_models.steps(self.preview(), REQUESTS)), [])

    def test_a_table_checked_in_another_folder_is_not_created_again(self):
        folder = self.root / "outputs/mosaic/team_models" / TABLE
        write(folder / "deployment.json", {"published": True, "reconciliation_passed": True})
        schema, _, table = TABLE.partition(".")
        write(
            folder / "plan.json",
            {"datasource_id": "A" * 32, "namespace": schema, "table": table},
        )
        result = self.preview()
        self.assertEqual(result["tables"][0]["elsewhere"], "team_models")
        self.assertEqual(list(mosaic_models.steps(result, REQUESTS)), [])

    def test_groups_need_one_table_and_tables_must_exist(self):
        with self.assertRaises(ValueError):
            self.preview(tables=["nope.missing"])
        result = self.preview(tables=[TABLE], groups=["borough", "agency"])
        self.assertEqual(result["tables"][0]["groups"], ["borough", "agency"])


class OnboardingPlanTests(TestCase):
    def test_tableau_internal_columns_are_not_warehouse_columns(self):
        source = SimpleNamespace(
            id="ds",
            table="s.t",
            joins=(),
            custom_sql=None,
            connection={"class": "postgres", "dbname": "tab2strategy"},
        )

        def field(name, hidden=False):
            return SimpleNamespace(
                id=name,
                source_name=name,
                datatype="string",
                datasource_id="ds",
                formula=None,
                hidden=hidden,
            )

        workbook = SimpleNamespace(
            sources=[source],
            fields=[
                field("[agency]"),
                field("[__tableau_internal_object_id__].[t_0123456789ABCDEF]"),
                field("[:Measure Names]"),
                # Hidden fields Tableau left out of an extract; a hidden real column stays.
                field("[Created Date]", hidden=True),
                field("[borough]", hidden=True),
            ],
            source_sha256="x",
        )
        plan = make_plan(workbook, "s.t", "A" * 32, "folder", "tab2strategy", "Test")
        self.assertEqual([a["column"] for a in plan["attributes"]], ["agency", "borough"])
