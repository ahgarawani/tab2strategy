from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from stc_migration.interfaces.console import Console
from stc_migration.adapters.evidence.inventory import Control
from stc_migration.bootstrap import Pipeline
from stc_migration.interfaces.workbook_run import run_workbook
from test_control_cli import fixture


class WorkbookRunTests(unittest.TestCase):
    def test_missing_and_matching_bindings_are_reported_per_dashboard(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "review.twb"
            fixture(source)
            tree = ET.parse(source)
            datasource = tree.find("./datasources/datasource")
            datasource.set("name", "ds")
            datasource.find("connection").set("dbname", "stc_poc")
            view = tree.find("./worksheets/worksheet/table/view")
            ET.SubElement(ET.SubElement(view, "datasources"), "datasource", name="ds")
            unused = ET.SubElement(tree.find("datasources"), "datasource", name="another")
            unused_conn = ET.SubElement(
                unused, "connection", {"class": "postgres", "dbname": "stc_poc"}
            )
            ET.SubElement(unused_conn, "relation", type="table", table="[demo].[unrelated]")
            tree.write(source)
            pipeline = Pipeline(root, Console(root))
            datasource_id = "A" * 32
            model = {
                "model_id": "B" * 32,
                "datasource_id": datasource_id,
                "physical_table": "demo.events",
            }
            with (
                patch(
                    "stc_migration.interfaces.workbook_run.credentials",
                    return_value={"STRATEGY_WAREHOUSE_DATASOURCE_ID": datasource_id},
                ),
                patch(
                    "stc_migration.interfaces.workbook_run.discover",
                    side_effect=[(1, [{**model, "datasource_id": "C" * 32}]), (1, [model])],
                ),
                patch.object(pipeline, "plan") as planner,
            ):
                missing = run_workbook(pipeline, source, "missing")
                found = run_workbook(pipeline, source, "found")
                planner.assert_not_called()
            self.assertEqual(missing["dashboards"][0]["status"], "needs_review")
            self.assertIn("demo.events", missing["dashboards"][0]["reason"])
            self.assertEqual(found["dashboards"][0]["status"], "needs_reference")
            self.assertEqual(found["dashboards"][0]["source_tables"], ["demo.events"])
            control = Control(root)
            try:
                control.sync()
                result = control.objects("dashboard")[0]
                self.assertEqual(result["state"], "needs_reference")
                self.assertEqual(result["worksheet_migrations"][0]["reason"], result["reason"])
            finally:
                control.close()
