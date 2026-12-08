import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from stc_migration.adapters.environment import settings_file
from stc_migration.adapters.translation.zoned_dashboard import dashboard_readiness
from stc_migration.domain import progress
from stc_migration.interfaces.dashboard_progress import dashboard_progress, render_lines
from stc_migration.interfaces.terminal_workspace import result_message, zoned_plan_text

REPO = Path(__file__).resolve().parents[1]
EXAMPLES = REPO / "examples"


class StepTests(TestCase):
    def test_steps_are_fixed_and_numbered(self):
        self.assertEqual(
            progress.STEP_KEYS,
            ("read", "data", "create", "charts", "finish", "numbers", "saved"),
        )
        # Every recorded stage of both routes maps onto the fixed steps.
        for mapping in (progress.ZONED_STAGES, progress.PIPELINE_STAGES):
            for steps in mapping.values():
                self.assertTrue(set(steps) <= set(progress.STEP_KEYS))

    def test_a_failed_stage_stops_its_step_and_later_steps_wait(self):
        steps = progress.steps_from_stages(
            {"bind": "succeeded", "create": "succeeded", "visuals": "failed"},
            progress.ZONED_STAGES,
        )
        states = [s["state"] for s in steps]
        self.assertEqual(
            states[:4], [progress.DONE, progress.DONE, progress.DONE, progress.STOPPED]
        )
        self.assertEqual(set(states[4:]), {progress.WAITING})
        self.assertEqual(progress.holding_step(steps)["key"], "charts")

    def test_a_step_the_route_has_no_stage_for_is_skipped(self):
        steps = progress.steps_from_stages(
            {"extract": "succeeded", "dashboard": "succeeded"},
            progress.PIPELINE_STAGES,
            read_done=False,
        )
        self.assertEqual(steps[1]["state"], progress.SKIPPED)

    def test_plain_statuses(self):
        self.assertEqual(progress.plain_status("succeeded").label, "Done")
        self.assertEqual(progress.plain_status(None).label, "Not started")
        self.assertEqual(progress.plain_status("something new").label, "Needs attention")


class ReadinessTests(TestCase):
    def test_automatic_dashboard_has_nothing_to_do_by_hand(self):
        ready = dashboard_readiness(
            EXAMPLES / "exercises/categorized_requests.twb", "Pipeline Categorized Requests"
        )
        self.assertEqual([c["state"] for c in ready["charts"]], ["ready"])
        self.assertEqual([m["state"] for m in ready["metrics"]], ["ready"])

    def test_metric_without_a_rule_needs_a_person(self):
        ready = dashboard_readiness(
            str(EXAMPLES / "exercises/double_requests.twb"), "Manual Double Requests"
        )
        self.assertEqual(ready["metrics"][0]["state"], "manual")
        self.assertEqual(ready["metrics"][0]["formula"], "COUNT([unique_key]) * 2")

    def test_chart_without_a_recipe_needs_a_person(self):
        ready = dashboard_readiness(EXAMPLES / "requests/requests.twb", "Mosaic Requests")
        self.assertEqual(ready["charts"][0]["state"], "manual")

    def test_progress_marks_the_step_a_person_must_do(self):
        with TemporaryDirectory() as tmp:
            record = {"name": "Manual Double Requests", "state": "not_migrated"}
            result = dashboard_progress(tmp, record, EXAMPLES / "exercises/double_requests.twb")
        data = result["steps"][1]
        self.assertEqual((data["key"], data["mark"]), ("data", "✗"))
        text = "\n".join(render_lines(result))
        self.assertIn("✗ Double Requests", text)
        # A ✗ item means the dashboard cannot migrate on its own yet.
        self.assertIn("Needs attention", text)
        self.assertIn("need a person first", text)

    def test_needs_a_person_only_changes_unfinished_dashboards(self):
        from stc_migration.interfaces.dashboard_progress import effective_status

        manual = {"metrics": [{"state": "manual"}], "charts": [], "other": []}
        automatic = {"metrics": [{"state": "ready"}], "charts": [], "other": []}
        self.assertEqual(effective_status("not_migrated", manual).key, "attention")
        self.assertEqual(effective_status("planned", manual).key, "attention")
        self.assertEqual(effective_status("not_migrated", automatic).key, "not_started")
        self.assertEqual(effective_status("succeeded", manual).key, "done")
        self.assertEqual(effective_status("running", manual).key, "running")

    def test_statuses_of_every_dashboard(self):
        from stc_migration.interfaces.dashboard_progress import dashboard_statuses

        objects = [
            {"id": "w1", "kind": "workbook", "path": "exercises/double_requests.twb"},
            {"id": "w2", "kind": "workbook", "path": "exercises/categorized_requests.twb"},
            {
                "id": "d1",
                "kind": "dashboard",
                "parent": "w1",
                "state": "not_migrated",
                "name": "Manual Double Requests",
            },
            {
                "id": "d2",
                "kind": "dashboard",
                "parent": "w2",
                "state": "not_migrated",
                "name": "Pipeline Categorized Requests",
            },
        ]
        self.assertEqual(
            dashboard_statuses(EXAMPLES, objects), {"d1": "attention", "d2": "not_started"}
        )

    def test_progress_follows_the_newest_zoned_run(self):
        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "outputs/zoned_runs/demo"
            run.mkdir(parents=True)
            spec = {"dashboard": "Pipeline Categorized Requests", "source_sha256": "abc"}
            (run / "plan.json").write_text(json.dumps(spec))
            (run / "result.json").write_text(
                json.dumps(
                    {
                        "status": "failed",
                        "reason": "Bar colours differ.",
                        "current_step": "colors",
                        "steps": {
                            "bind": "succeeded",
                            "create": "succeeded",
                            "visuals": "succeeded",
                            "colors": "failed",
                        },
                    }
                )
            )
            record = {"name": spec["dashboard"], "state": "failed", "source_sha256": "abc"}
            result = dashboard_progress(
                tmp, record, EXAMPLES / "exercises/categorized_requests.twb"
            )
        self.assertEqual(result["status"]["label"], "Needs attention")
        self.assertEqual(result["holding"]["step"], "finish")
        self.assertIn("Bar colours differ.", "\n".join(render_lines(result)))


class SettingsTests(TestCase):
    def test_update_checks_keeps_a_backup_and_refuses_warehouse_settings(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text("STRATEGY_PROJECT_ID=" + "A" * 32 + "\n")
            self.assertIsNotNone(settings_file.update(path, "STRATEGY_PROJECT_ID", "short"))
            self.assertFalse((Path(tmp) / ".env.backup").exists())
            self.assertIsNone(settings_file.update(path, "STRATEGY_PROJECT_ID", "B" * 32))
            self.assertEqual(settings_file.read(path)["STRATEGY_PROJECT_ID"], "B" * 32)
            backup = Path(tmp) / ".env.backup"
            self.assertIn("A" * 32, backup.read_text())
            self.assertEqual(os.stat(backup).st_mode & 0o777, 0o600)
            self.assertIn("./dev env", settings_file.update(path, "PGDATABASE", "other"))

    def test_every_setting_has_a_plain_label(self):
        self.assertEqual(set(settings_file.LABELS), set(settings_file.BY_KEY))


class MessageTests(TestCase):
    def test_finished_workbook_counts_dashboards_by_plain_status(self):
        message = result_message(
            ["run-workbook", "x.twbx"],
            1,
            {"dashboards": [{"status": "succeeded"}, {"status": "failed"}]},
        )
        self.assertIn("1 done", message)
        self.assertIn("1 needs attention", message)

    def test_stopped_zoned_run_names_its_step(self):
        message = result_message(
            ["run-zoned", "demo"],
            1,
            {
                "name": "Sales",
                "status": "failed",
                "reason": "Bar colours differ.",
                "current_step": "colors",
            },
        )
        self.assertEqual(
            message, "Sales stopped at step add titles, filters and formats: Bar colours differ."
        )

    def test_plan_needing_a_check_says_so_first(self):
        plan = {
            "name": "demo",
            "source": "inputs/x.twbx",
            "dashboard": "Sales",
            "reason": "A metric is new.",
            "qualification": {
                "parameters": [],
                "metrics": [{"name": "Rate", "source_formula": "SUM([a])/SUM([b])"}],
                "timestamp_month_axes": [],
            },
            "charts": [],
            "actions": [],
            "canvas": {"width": 1000, "height": 800},
            "model_id": "M",
            "table": "t",
        }
        text = zoned_plan_text(plan)
        self.assertTrue(text.splitlines()[2].startswith("! Needs a one-time check"))
        self.assertIn("! New metric Rate", text)
        self.assertLess(text.index("NEEDS A ONE-TIME CHECK"), text.index("TECHNICAL DETAILS"))
