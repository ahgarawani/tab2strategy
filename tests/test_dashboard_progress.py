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


class UserTestFindingsTests(TestCase):
    """Problems found by using the screen on the real inventory."""

    def _with_filter_card(self, tmp):
        import xml.etree.ElementTree as ET

        source = EXAMPLES / "exercises/categorized_requests.twb"
        tree = ET.parse(source)
        dashboard = next(
            d
            for d in tree.getroot().iter("dashboard")
            if d.get("name") == "Pipeline Categorized Requests"
        )
        container = dashboard.find("./zones/zone")
        chart = next(z for z in container.iter("zone") if z.get("name"))
        card = ET.Element(
            "zone",
            {
                "name": chart.get("name"),
                "type-v2": "filter",
                "x": "0",
                "y": "0",
                "w": "10",
                "h": "10",
                "id": "99",
            },
        )
        container.insert(0, card)
        path = Path(tmp) / "card.twb"
        tree.write(path)
        return path

    def test_a_filter_card_is_not_another_copy_of_its_chart(self):
        from stc_migration.adapters.translation.zoned_dashboard import compile_zones

        with TemporaryDirectory() as tmp:
            path = self._with_filter_card(tmp)
            ready = dashboard_readiness(path, "Pipeline Categorized Requests")
            self.assertEqual(len(ready["charts"]), 1)
            self.assertIn("Filter card", [item["name"] for item in ready["other"]])
            from dataclasses import asdict

            from stc_migration.adapters.tableau.workbook_xml import parse_workbook
            from stc_migration.domain.workbook import normalize

            ir = asdict(normalize(parse_workbook(path)))
            model = {
                "published": True,
                "reconciliation_passed": True,
                "source_sha256": ir["source_sha256"],
                "model_id": "B" * 32,
                "attributes": [],
                "metrics": [],
            }
            with self.assertRaisesRegex(ValueError, "zone: filter"):
                compile_zones(path, model, "Pipeline Categorized Requests", "A" * 32)

    def test_metrics_already_in_mosaic_count_as_ready(self):
        from stc_migration.interfaces.dashboard_progress import mosaic_metrics, with_mosaic

        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "outputs/mosaic/m/t"
            folder.mkdir(parents=True)
            (folder / "plan.json").write_text(
                json.dumps(
                    {
                        "plan_sha256": "p",
                        "datasource_id": "D",
                        "metrics": [
                            {"source_id": "s", "source_formula": "COUNT([unique_key]) * 2"}
                        ],
                    }
                )
            )
            (folder / "deployment.json").write_text(
                json.dumps(
                    {
                        "plan_sha256": "p",
                        "published": True,
                        "reconciliation_passed": True,
                        "metrics": [{"source_id": "s", "name": "Double Requests"}],
                    }
                )
            )
            (Path(tmp) / ".env").write_text("STRATEGY_WAREHOUSE_DATASOURCE_ID=D\n")
            known = mosaic_metrics(tmp)
            (Path(tmp) / ".env").write_text("STRATEGY_WAREHOUSE_DATASOURCE_ID=OTHER\n")
            self.assertEqual(mosaic_metrics(tmp), set())
        ready = dashboard_readiness(
            EXAMPLES / "exercises/double_requests.twb", "Manual Double Requests"
        )
        metric = with_mosaic(ready, known)["metrics"][0]
        self.assertEqual(
            (metric["state"], metric["kind"]), ("ready", "Already in the Mosaic model")
        )
        # The cached readiness itself is unchanged.
        self.assertEqual(ready["metrics"][0]["state"], "manual")

    def test_a_done_dashboard_stays_done_after_a_later_plan(self):
        with TemporaryDirectory() as tmp:
            run = Path(tmp) / "outputs/zoned_runs/retest"
            run.mkdir(parents=True)
            spec = {"dashboard": "Manual Double Requests", "source_sha256": "abc"}
            (run / "plan.json").write_text(json.dumps(spec))
            record = {"name": spec["dashboard"], "state": "migrated", "source_sha256": "abc"}
            result = dashboard_progress(tmp, record, EXAMPLES / "exercises/double_requests.twb")
        self.assertEqual(result["status"]["label"], "Done")
        self.assertTrue(all(step["mark"] == "✓" for step in result["steps"]))
        self.assertIn("A later plan, retest, was made but not run.", result["notes"][0])

    def test_help_puts_guides_first_and_folds_developer_topics(self):
        from stc_migration.interfaces.terminal_workspace import help_rows

        glossary = [
            {"key": "grain", "section": "terms", "title": "Grain", "description": "Rows."},
            {"key": "ir", "section": "terms", "title": "IR", "description": "Internal."},
            {"key": "failed", "section": "states", "title": "failed", "description": "Stopped."},
        ]
        rows = help_rows(glossary)
        self.assertEqual(rows[0].cells, ("What this tool does", "Start here"))
        self.assertEqual(rows[-2].cells, ("Grain", "Words"))
        self.assertEqual(rows[-1].key, "help:developers")
        expanded = help_rows(glossary, developers=True)
        state = next(r for r in expanded if r.key == "failed")
        self.assertIn("Shown on screen as: ! Needs attention", state.data["text"])

    def test_wrapped_prose_does_not_gain_stray_indents(self):
        from stc_migration.interfaces.terminal_workspace import lines_for

        prose = lines_for("word " * 30, 40)
        self.assertTrue(all(not line.startswith(" ") for line in prose))
        marked = lines_for("✗ " + "word " * 20, 40)
        self.assertTrue(all(line.startswith("  ") for line in marked[1:]))
        self.assertTrue(all(not line.startswith("   ") for line in marked[1:]))
