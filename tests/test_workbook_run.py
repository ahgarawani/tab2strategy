from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

from tab2strategy.interfaces.console import Console
from tab2strategy.adapters.evidence.inventory import Control
from tab2strategy.bootstrap import Pipeline
from tab2strategy.interfaces.workbook_run import run_workbook
from test_control_cli import fixture


class WorkbookRunTests(unittest.TestCase):
    def test_zoned_run_checks_browser_before_creating_dashboard(self):
        from tab2strategy.application.zoned_workflow import run_zoned
        from tab2strategy.domain.errors import PipelineError

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pipeline = Pipeline(root, Console(root))
            run = root / "outputs/zoned_runs/native"
            (run / "model").mkdir(parents=True)
            source = run / "source.twb"
            fixture(source)
            fingerprint = pipeline.store.digest(source)
            pipeline.store.write(
                run / "plan.json",
                {
                    "source": "example.twb",
                    "dashboard": "Lab",
                    "source_sha256": fingerprint,
                    "source_file_sha256": fingerprint,
                    "model_evidence": str(run / "model"),
                },
            )
            pipeline.store.write(run / "model/deployment.json", {})
            create = Mock()
            result = run_zoned(
                pipeline,
                "native",
                check_browser=Mock(side_effect=PipelineError("Chromium is missing for this user.")),
                create_verified_dashboard=create,
                worker_command=Mock(),
            )
            self.assertEqual(result["status"], "failed")
            self.assertIn("Chromium is missing", result["reason"])
            create.assert_not_called()

    def test_zoned_plan_needing_review_is_saved_without_using_the_run_name(self):
        from tab2strategy.application.zoned_workflow import plan_zoned

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pipeline = Pipeline(root, Console(root))
            source = root / "example.twb"
            fixture(source)
            preview = {
                "source_sha256": "s",
                "model_id": "M",
                "canvas": {},
                "charts": [],
                "filters": [],
                "qualification": {"parameters": [], "metrics": [], "timestamp_month_axes": []},
            }
            result = plan_zoned(
                pipeline,
                str(source),
                "Lab",
                "review-me",
                parse_workbook=Mock(
                    return_value={"dashboards": [{"name": "Lab", "worksheets": []}]}
                ),
                model_bindings=Mock(
                    return_value={"state": {}, "table": "t", "path": "p", "reference": {}}
                ),
                compile_zones=Mock(return_value=preview),
            )
            run = root / "outputs/zoned_runs/review-me"
            self.assertEqual(result["status"], "needs_review")
            self.assertEqual(Path(result["review_path"]), run / "review.json")
            self.assertEqual(pipeline.store.read(run / "review.json")["status"], "needs_review")
            self.assertFalse((run / "plan.json").exists())

    def test_missing_and_matching_bindings_are_reported_per_dashboard(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "review.twb"
            fixture(source)
            tree = ET.parse(source)
            datasource = tree.find("./datasources/datasource")
            datasource.set("name", "ds")
            datasource.find("connection").set("dbname", "tab2strategy")
            view = tree.find("./worksheets/worksheet/table/view")
            ET.SubElement(ET.SubElement(view, "datasources"), "datasource", name="ds")
            unused = ET.SubElement(tree.find("datasources"), "datasource", name="another")
            unused_conn = ET.SubElement(
                unused, "connection", {"class": "postgres", "dbname": "tab2strategy"}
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
                    "tab2strategy.interfaces.workbook_run.credentials",
                    return_value={"STRATEGY_WAREHOUSE_DATASOURCE_ID": datasource_id},
                ),
                patch(
                    "tab2strategy.interfaces.workbook_run.discover",
                    side_effect=[
                        (1, [{**model, "datasource_id": "C" * 32}]),
                        (1, [model]),
                        (1, [model]),
                    ],
                ),
                patch.object(pipeline, "plan") as planner,
            ):
                missing = run_workbook(pipeline, source, "missing")
                found = run_workbook(pipeline, source, "found")
                planner.assert_not_called()
                with patch(
                    "tab2strategy.interfaces.workbook_run.execute_zoned_dashboard",
                    return_value={"status": "succeeded", "dashboard_id": "D" * 32},
                ) as native:
                    zoned = run_workbook(pipeline, source, "native", zoned=True)
                    native.assert_called_once()
                (native_row,) = zoned["dashboards"]
                self.assertEqual(native_row["dashboard_id"], "D" * 32)
                self.assertEqual(native_row["status"], "target_verified_source_or_parity_pending")
                self.assertEqual(native.call_args.args[3]["models"], ["B" * 32])
                self.assertEqual(zoned["status"], "incomplete")
            self.assertEqual(missing["dashboards"][0]["status"], "needs_review")
            self.assertIn("demo.events", missing["dashboards"][0]["reason"])
            self.assertEqual(found["dashboards"][0]["status"], "needs_reference")
            self.assertEqual(found["dashboards"][0]["source_tables"], ["demo.events"])
            (root / "outputs/workbook_runs/native/result.json").unlink()
            control = Control(root)
            try:
                control.sync()
                result = control.objects("dashboard")[0]
                self.assertEqual(result["state"], "needs_reference")
                self.assertEqual(result["worksheet_migrations"][0]["reason"], result["reason"])
            finally:
                control.close()
