"""Console contracts use offline inputs and fake adapters, never simulate vendor proof."""

import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

from stc_migration.interfaces.console import Console
from stc_migration.interfaces.control_cli import main, artifact_path
from stc_migration.bootstrap import Pipeline
from stc_migration.domain.errors import PipelineError
from stc_migration.adapters.evidence.run_store import locked, read
from stc_migration.adapters.strategy.deploy import plan_model
import sys


def fixture(path, formula="COUNT([unique_key])"):
    root = ET.Element("workbook")
    ds = ET.SubElement(ET.SubElement(root, "datasources"), "datasource", name="ds")
    conn = ET.SubElement(ds, "connection", {"class": "postgres"})
    ET.SubElement(conn, "relation", type="table", table="[demo].[events]")
    for name in ("agency", "unique_key"):
        ET.SubElement(
            ds,
            "column",
            name="[" + name + "]",
            caption="Agency" if name == "agency" else name,
            datatype="string",
            role="dimension",
        )
    c = ET.SubElement(
        ds, "column", name="[Requests]", caption="Requests", datatype="integer", role="measure"
    )
    ET.SubElement(c, "calculation", formula=formula)
    ws = ET.SubElement(ET.SubElement(root, "worksheets"), "worksheet", name="Requests by Agency")
    table = ET.SubElement(ws, "table")
    view = ET.SubElement(table, "view")
    ET.SubElement(view, "aggregation", value="true")
    ET.SubElement(table, "rows").text = "[ds].[none:agency:nk]"
    ET.SubElement(table, "cols").text = "[ds].[usr:Requests:qk]"
    ET.SubElement(ET.SubElement(ET.SubElement(table, "panes"), "pane"), "mark", {"class": "Bar"})
    dash = ET.SubElement(ET.SubElement(root, "dashboards"), "dashboard", name="Lab")
    ET.SubElement(
        ET.SubElement(dash, "zones"),
        "zone",
        name="Requests by Agency",
        x="0",
        y="0",
        w="100000",
        h="100000",
    )
    ET.ElementTree(root).write(path)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "inputs").mkdir()
        self.source = self.root / "inputs/lab.twb"
        fixture(self.source)
        self.export = self.root / "tableau.tsv"
        self.export.write_text("Agency\t\nA\t2\nB\t0\n")
        self.console = Console(self.root, stream=io.StringIO(), error_stream=io.StringIO())
        self.calls = []
        self.fail = None

        def adapter(command, log, progress):
            self.calls.append(command)
            script = command[2].rsplit(".", 1)[-1] + ".py"
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text("Offline test adapter; no real vendor call\n")
            if script == self.fail:
                return 7
            return 0

        self.pipeline = Pipeline(self.root, self.console, adapter)

    def tearDown(self):
        self.temp.cleanup()

    def plan(self, **kwargs):
        return self.pipeline.plan(self.source, "lab", tableau_export=self.export, **kwargs)

    def test_offline_plan_artifacts_and_auto_profile_preserve_references(self):
        state = self.plan()
        self.assertEqual(state["status"], "ready")
        self.assertEqual(self.calls, [])
        folder, spec, _ = self.pipeline.load("lab")
        self.assertEqual(spec["route"], "mosaic")
        self.assertTrue((folder / "extraction/workbook_ir.json").exists())
        preview = read(folder / "planning/visual-plan.json")
        self.assertTrue(preview["preview_only"])
        self.assertTrue(preview["plan"]["consumes_mosaic_model"])
        self.assertIsNone(preview["plan"]["model_id"])
        self.assertIsNone(preview["plan"]["source_sql"])
        self.assertEqual(
            read(spec["validation"])["tableau_exports"]["requests"]["header"], ["Agency", ""]
        )
        self.export.write_text("Original changed after plan; pinned export must remain unchanged")
        self.pipeline.verify_inputs(spec)
        self.assertIn("A\t2", Path(spec["validation_inputs"][0]["snapshot"]).read_text())

    def test_resume_does_not_repeat_completed_creates_or_waive_full_acceptance(self):
        self.plan()
        self.fail = "author_visual_dashboard.py"
        with self.assertRaises(PipelineError):
            self.pipeline.run("lab")
        self.assertEqual(self.pipeline.load("lab")[2]["status"], "failed")
        self.fail = None
        state = self.pipeline.run("lab")
        scripts = [c[2].rsplit(".", 1)[-1] + ".py" for c in self.calls]
        self.assertEqual(scripts.count("deploy_mosaic.py"), 1)
        self.assertEqual(scripts.count("deploy_mosaic_visual.py"), 1)
        self.assertEqual(scripts.count("author_visual_dashboard.py"), 2)
        self.assertEqual(state["status"], "succeeded")
        self.assertFalse(state["full_migration_verified"])
        visual = next(s for s in state["stages"] if s["key"] == "visual")
        self.assertEqual(visual["exit_code"], 0)
        self.assertEqual(visual["attempt_history"][0]["exit_code"], 7)
        self.assertTrue(all("--report-mode" not in c for c in self.calls))

    def test_source_change_blocks_all_writes(self):
        self.plan()
        self.source.write_text(self.source.read_text() + "\n")
        with self.assertRaisesRegex(PipelineError, "source changed"):
            self.pipeline.run("lab")
        self.assertEqual(self.calls, [])

    def test_reference_required_before_any_vendor_action_and_configurable(self):
        state = self.pipeline.plan(self.source, "lab")
        self.assertEqual(state["status"], "needs_reference")
        with self.assertRaisesRegex(PipelineError, "Reference required"):
            self.pipeline.run("lab")
        self.assertEqual(self.calls, [])
        self.pipeline.configure("lab", tableau_export=self.export)
        self.assertEqual(self.pipeline.load("lab")[2]["status"], "ready")

    def test_blank_and_duplicate_tableau_keys_stop_automatic_planning(self):
        for rows, diagnostic in [
            ("\t1\n", "Blank Tableau grouping key"),
            ("A\t1\nA\t2\n", "Duplicate Tableau grouping keys"),
        ]:
            with self.subTest(diagnostic=diagnostic):
                self.export.write_text("Agency\t\n" + rows)
                with self.assertRaisesRegex(PipelineError, diagnostic):
                    self.pipeline.plan(
                        self.source, diagnostic.split()[0], tableau_export=self.export
                    )
        self.assertEqual(self.calls, [])

    def test_unsupported_calculation_is_a_retained_rejected_plan(self):
        fixture(self.source, "COUNTD([unique_key])")
        with self.assertRaises(ValueError):
            self.plan()
        folder = self.pipeline.folder("lab")
        self.assertEqual(read(folder / "run.json")["status"], "needs_review")
        self.assertTrue((folder / "extraction/exceptions.json").exists())
        self.assertEqual(self.calls, [])

    def test_workbook_assessment_reports_each_route_without_creating_a_run(self):
        tree = ET.parse(self.source)
        dashboards = tree.getroot().find("dashboards")
        unsupported = ET.SubElement(dashboards, "dashboard", name="Missing Worksheet")
        ET.SubElement(ET.SubElement(unsupported, "zones"), "zone", name="Unknown")
        tree.write(self.source)
        package = self.source.with_suffix(".twbx")
        with zipfile.ZipFile(package, "w") as workbook:
            workbook.write(self.source, "lab.twb")

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(["assess", "--source", str(package), "--json"], self.root)

        self.assertEqual(code, 0)
        data = json.loads(output.getvalue())
        self.assertEqual(data["source"]["dashboard_count"], 2)
        self.assertNotEqual(data["source"]["file_sha256"], data["source"]["workbook_sha256"])
        self.assertEqual(data["route_counts"]["mosaic"], {"needs_reference": 1, "needs_review": 1})
        self.assertEqual(data["route_counts"]["sql"], {"needs_review": 2})
        self.assertEqual(data["planning_blockers"][0]["dashboard_count"], 2)
        valid, missing = data["dashboards"]
        self.assertEqual(valid["worksheets"][0]["marks"], ["Bar"])
        self.assertEqual(valid["routes"]["mosaic"]["metric_rules"], ["physical_count_v1"])
        self.assertIn("exactly one worksheet", missing["routes"]["mosaic"]["reason"])
        self.assertEqual(missing["routes"]["mixed"]["status"], "requires_profile")
        self.assertFalse(self.pipeline.runs.exists())

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(
                ["assess", "--source", str(self.source), "--dashboard", "Lab", "--json"], self.root
            )
        self.assertEqual(code, 0)
        selected = json.loads(output.getvalue())
        self.assertEqual([item["name"] for item in selected["dashboards"]], ["Lab"])
        self.assertEqual(selected["source"]["workbook_sha256"], data["source"]["workbook_sha256"])

    def test_run_lock_blocks_second_writer(self):
        self.plan()
        with locked(self.pipeline.folder("lab")):
            with self.assertRaisesRegex(PipelineError, "Another process"):
                self.pipeline.run("lab")
        self.assertEqual(self.calls, [])

    def test_validation_requires_existing_targets_and_never_publishes(self):
        self.plan()
        with self.assertRaisesRegex(PipelineError, "Targets do not exist"):
            self.pipeline.run("lab", True)
        folder, _, _ = self.pipeline.load("lab")
        for path in [folder / "model/deployment.json", folder / "dashboard/dashboard.json"]:
            path.parent.mkdir(exist_ok=True)
            path.write_text("{}")
        state = self.pipeline.run("lab", True)
        self.assertEqual(state["status"], "partially_validated")
        self.assertEqual(
            [c[2].rsplit(".", 1)[-1] + ".py" for c in self.calls],
            ["reconcile_mosaic.py", "reconcile_dashboard.py"],
        )
        self.assertTrue(all("--publish-to-own-library" not in c for c in self.calls))

    def test_profile_and_export_snapshots_cannot_be_silently_modified(self):
        self.plan()
        _, spec, _ = self.pipeline.load("lab")
        Path(spec["validation_inputs"][0]["snapshot"]).write_text("tampered")
        with self.assertRaisesRegex(PipelineError, "reference snapshot changed"):
            self.pipeline.run("lab")
        self.assertEqual(self.calls, [])

    def test_json_mode_is_parseable_even_when_color_is_forced(self):
        self.plan()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["status", "lab", "--color", "always", "--json"], self.root)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["name"], "lab")
        self.assertNotIn("\x1b", out.getvalue())

    def test_artifact_inspection_and_traversal_protection(self):
        self.plan()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(
                ["inspect", "lab", "ir", "--path", "fields.0.source_name", "--json"], self.root
            )
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue()), "[agency]")
        with self.assertRaises(PipelineError):
            artifact_path(self.pipeline.folder("lab"), "../../../../.env")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["inspect", str(self.root), ".env", "--json"], self.root)
        self.assertEqual(code, 2)
        self.assertIn("error", json.loads(out.getvalue()))

    def test_redaction_does_not_hide_semantic_expression_tokens(self):
        (self.root / ".env").write_text("STRATEGY_PASSWORD=local-test-password\n")
        c = Console(self.root, stream=io.StringIO())
        data = c.redact(
            {
                "password": "other-value",
                "expression": {"tokens": [{"value": "COUNT(x)"}]},
                "error": "local-test-password failed",
            }
        )
        self.assertEqual(data["password"], "<redacted>")
        self.assertEqual(data["expression"]["tokens"][0]["value"], "COUNT(x)")
        self.assertNotIn("local-test-password", data["error"])

    def test_no_color_respects_environment_and_explicit_override(self):
        class Terminal(io.StringIO):
            def isatty(self):
                return True

        with patch.dict(os.environ, {"NO_COLOR": "1"}):
            self.assertFalse(Console(self.root, stream=Terminal()).color)
        c = Console(self.root, color="always", stream=Terminal())
        c.say("Ready", "good")
        self.assertIn("\x1b[32m", c.out.getvalue())

    def test_semantic_only_mode_stops_then_resumes_remaining_stages(self):
        self.plan()
        state = self.pipeline.run("lab", until="model-check")
        self.assertEqual(state["status"], "awaiting_next_stage")
        self.assertEqual(
            [c[2].rsplit(".", 1)[-1] + ".py" for c in self.calls],
            ["deploy_mosaic.py", "reconcile_mosaic.py"],
        )
        self.pipeline.run("lab")
        self.assertEqual(len(self.calls), 5)

    def test_exact_qualified_model_provenance_is_reused_but_retired_ids_are_not(self):
        self.plan()
        folder, spec, _ = self.pipeline.load("lab")
        prior = plan_model(self.source, "A" * 32, "B" * 32, serve_mode="in_memory")
        old = self.root / "outputs/mosaic/old"
        old.mkdir(parents=True)
        (old / "plan.json").write_text(json.dumps(prior))
        state = {
            "source_sha256": spec["source_sha256"],
            "plan_sha256": prior["plan_sha256"],
            "model_id": "C" * 32,
            "committed": True,
            "published": True,
            "query_verified": True,
            "reconciliation_passed": True,
            "steps": [],
        }
        (old / "deployment.json").write_text(json.dumps(state))
        self.pipeline.reuse_model(folder, spec, {"C" * 32})
        self.assertFalse((folder / "model").exists())
        self.pipeline.reuse_model(folder, spec, set())
        self.assertEqual(read(folder / "model/deployment.json")["model_id"], "C" * 32)
        self.assertEqual(read(folder / "model-reuse.json")["evidence"], str(old))

    def test_execution_logs_are_redacted_before_persistence(self):
        (self.root / ".env").write_text("STRATEGY_PASSWORD=local-test-password\n")
        p = Pipeline(self.root, Console(self.root, stream=io.StringIO()))
        log = self.root / "stage.log"
        code = p.execute(
            [sys.executable, "-c", "print('local-test-password')"], log, lambda m: None
        )
        self.assertEqual(code, 0)
        self.assertEqual(log.read_text(), "<redacted>\n")

    def test_invalid_json_mode_arguments_return_json_error(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["plan", "--json"], self.root)
        self.assertEqual(code, 2)
        self.assertIn("error", json.loads(out.getvalue()))

    def test_target_names_are_checked_before_vendor_deployment(self):
        self.plan()
        _, spec, _ = self.pipeline.load("lab")
        self.assertEqual(spec["target_name"], "Lab - lab")
        source = self.root / "inputs/bad.twb"
        fixture(source)
        with self.assertRaisesRegex(PipelineError, "target-name"):
            self.pipeline.plan(source, "bad-name", target_name="Invalid [name]")
        self.assertEqual(self.calls, [])

    def test_retired_target_is_historical_and_cannot_be_resumed(self):
        self.plan()
        folder, _, _ = self.pipeline.load("lab")
        target = folder / "dashboard"
        target.mkdir()
        (target / "dashboard.json").write_text(json.dumps({"dashboard_id": "D" * 32}))
        ledger = self.root / "outputs/cleanup"
        ledger.mkdir()
        (ledger / "retirement_results.json").write_text(
            json.dumps({"events": [{"id": "D" * 32, "deleted": True}]})
        )
        self.assertEqual(self.pipeline.load("lab")[2]["target_lifecycle"], "retired")
        with self.assertRaisesRegex(PipelineError, "retired vendor"):
            self.pipeline.run("lab")
        self.assertEqual(self.calls, [])

    def test_required_missing_colors_stop_before_any_vendor_action(self):
        with self.assertRaisesRegex(PipelineError, "Explicit source mark colors"):
            self.plan(preserve_colors=True)
        self.assertEqual(self.calls, [])

    def test_packaged_workbook_preserves_both_file_and_definition_revisions(self):
        package = self.root / "inputs/lab.twbx"
        with zipfile.ZipFile(package, "w") as z:
            z.writestr("nested/lab.twb", self.source.read_bytes())
        self.pipeline.plan(package, "packaged", tableau_export=self.export)
        folder, spec, _ = self.pipeline.load("packaged")
        from hashlib import sha256

        self.assertEqual(spec["source_sha256"], sha256(self.source.read_bytes()).hexdigest())
        self.assertEqual(spec["source_file_sha256"], sha256(package.read_bytes()).hexdigest())
        self.assertNotEqual(spec["source_sha256"], spec["source_file_sha256"])
        self.pipeline.verify_inputs(spec)
        with zipfile.ZipFile(package, "a") as z:
            z.writestr("new-asset.txt", "changed package")
        with self.assertRaisesRegex(PipelineError, "source changed"):
            self.pipeline.verify_inputs(spec)

    def test_rejected_plan_status_explains_why_without_a_deployable_spec(self):
        fixture(self.source, "COUNTD([unique_key])")
        with self.assertRaises(ValueError):
            self.plan()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["status", "lab", "--json"], self.root)
        data = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(data["status"], "needs_review")
        self.assertTrue(data["error"])

    def test_rejected_attempt_is_reviewable_before_sync(self):
        from stc_migration.adapters.evidence.inventory import Control

        fixture(self.source, "COUNTD([unique_key])")
        with self.assertRaises(ValueError):
            self.plan()
        control = Control(self.root)
        try:
            item = next(r for r in control.reviews() if r["code"] == "PLAN_REJECTED")
            self.assertEqual(item["run"], "lab")
            self.assertEqual(item["detail"], self.pipeline.state("lab")["error"])
            decision = control.template(item["review_id"])
            decision.update(reviewed_by="analyst", reason="Needs a qualified distinct-count rule")
            control.apply(decision)
            control.sync()
            self.assertEqual(
                next(r for r in control.reviews() if r["code"] == "PLAN_REJECTED")["status"],
                "deferred",
            )
            self.assertEqual(self.pipeline.state("lab")["status"], "needs_review")
        finally:
            control.close()

    def test_normal_cli_run_captures_replayable_stage_ir(self):
        from stc_migration.bootstrap import Debugger

        self.plan()
        with (
            patch("stc_migration.interfaces.control_cli.Pipeline", return_value=self.pipeline),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            code = main(["run", "lab", "--until", "model", "--json"], self.root)
        self.assertEqual(code, 0)
        debug = Debugger(self.pipeline)
        snapshots = debug.status("lab")["snapshots"]
        self.assertEqual(
            [(s["stage"], s["phase"]) for s in snapshots], [("model", "before"), ("model", "after")]
        )
        replay = debug.replay(
            "lab", snapshot=snapshots[-1]["id"], artifact="extraction/workbook_ir.json"
        )
        self.assertEqual(
            replay["artifact"]["source_sha256"], self.pipeline.state("lab")["source_sha256"]
        )


if __name__ == "__main__":
    unittest.main()
