"""Data-first UI and subprocess contracts; no real vendor execution."""

from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from stc_migration.interfaces.control_cli import build_parser, STATES
from stc_migration.interfaces.terminal_workspace import (
    Workspace,
    CommandJob,
    JobProgress,
    run_workspace,
    lines_for,
    render,
)
from stc_migration.interfaces.terminal_menu import read_key
from test_terminal_menu import Keys, Screen


class Backend:
    def __init__(self):
        self.calls = []
        self.points = []

    def query(self, args):
        self.calls.append(args)
        command = args[0]
        if command == "runs":
            return [{"name": "demo", "status": "ready", "route": "mosaic"}]
        if command == "status":
            if len(args) > 1:
                return {
                    "name": "demo",
                    "status": "ready",
                    "stages": [{"key": "model", "status": "pending"}],
                }
            return {"objects_by_kind": {"dashboard": 2}}
        if command == "list":
            return [
                {
                    "id": "dashboard:1",
                    "name": "Finance",
                    "kind": "dashboard",
                    "state": "not_migrated",
                },
                {"id": "worksheet:2", "name": "Network", "kind": "worksheet", "state": "candidate"},
            ]
        if command == "show":
            return {"id": args[1], "detail": "Visible immediately"}
        if command == "progress" and len(args) == 1:
            return {"dashboard:1": "attention"}
        if command == "reviews":
            return [
                {
                    "review_id": "review:1",
                    "code": "LOD",
                    "status": "pending_human_review",
                    "detail": "Grain requires review",
                }
            ]
        if command == "artifacts":
            return {"artifacts": [{"path": "extraction/workbook_ir.json", "bytes": 200}]}
        if command == "inspect":
            return {"fields": [{"name": "Requests", "formula": "COUNT([key])"}]}
        if command == "doctor":
            return {
                "checks": [{"check": "Python", "available": True, "detail": "Local dependency"}]
            }
        if command == "glossary":
            return [
                {
                    "key": "grain",
                    "title": "Grain",
                    "section": "terms",
                    "description": "Level of aggregation",
                }
            ]
        if command == "debug":
            if len(args) > 2 and args[2] == "breakpoints":
                self.points = args[-1].split(",") if args[-1] else []
            return {
                "run": "demo",
                "status": "ready",
                "next_stage": "model",
                "breakpoints": self.points,
                "context": {"route": "mosaic"},
                "target": {},
                "snapshots": [],
                "stages": [
                    {"key": "extract", "title": "Extract", "status": "succeeded"},
                    {"key": "model", "title": "Deploy model", "status": "pending"},
                ],
            }
        raise AssertionError(args)


class Terminal(Keys):
    KEY_PPAGE, KEY_NPAGE = 339, 338
    KEY_F2, KEY_F3, KEY_F4 = 266, 267, 268


class Display(Screen):
    def timeout(self, value):
        pass


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.backend = Backend()
        self.app = Workspace(Path("."), build_parser(), STATES, self.backend, color=False)

    def test_stage_progress_tracks_eta_and_does_not_finish_early(self):
        progress = JobProgress()
        self.assertIn("ETA pending", progress.label(0, 0))
        seconds = {"bind": 10, "author": 40}
        progress.update({"seconds": seconds, "completed": [], "active": "bind", "label": "Bind"}, 0)
        self.assertIn("10%  ETA ~45s", progress.label(5, 0))
        progress.update(
            {"seconds": seconds, "completed": ["bind"], "active": "author", "label": "Author"}, 15
        )
        self.assertIn("20%  ETA ~1m 00s", progress.label(15, 0))
        self.assertIn("92%  ETA recalculating", progress.label(90, 0))
        progress.update({"seconds": seconds, "completed": ["bind", "author"], "active": None}, 91)
        self.assertIn("100%  Stages complete", progress.label(91, 0))

    def test_layout_regions_and_content_at_supported_sizes(self):
        from types import SimpleNamespace
        from stc_migration.interfaces.terminal_workspace import Row

        class Canvas(Display):
            def erase(self):
                self.grid = {}
                self.overlaps = []

            def addnstr(self, y, x, text, n, style=0):
                for offset, char in enumerate(str(text)[:n]):
                    cell = (y, x + offset)
                    if cell in self.grid:
                        self.overlaps.append(cell)
                    self.grid[cell] = char

            def text(self):
                return "\n".join(
                    "".join(self.grid.get((y, x), " ") for x in range(self.size[1]))
                    for y in range(self.size[0])
                )

        self.app.view.rows = [Row(str(i), (f"Run {i}", "ready", "mosaic"), {}) for i in range(20)]
        self.app.detail = "\n".join(f"Detail {i}" for i in range(50))
        for width, height in [(72, 18), (100, 25), (130, 32)]:
            for running in (False, True):
                with self.subTest(width=width, height=height, running=running):
                    self.app.job = (
                        SimpleNamespace(
                            code=None, started=time.monotonic(), lines=["recent output"]
                        )
                        if running
                        else None
                    )
                    self.app.scroll = 999
                    screen = Canvas([], height=height, width=width)
                    render(screen, Terminal, self.app, 0)
                    text = screen.text()
                    self.assertFalse(screen.overlaps)
                    self.assertIn("? help", text)
                    self.assertIn("Q exit", text)
                    self.assertIn(
                        "Run 6", text
                    )  # minimum size still shows seven records while running
                    if running:
                        self.assertIn("recent output", text)
                    if width >= 110:
                        self.assertIn("DETAILS", text)
                        self.assertIn("Detail 49", text)
                    self.assertTrue(all(0 <= y < height and 0 <= x < width for y, x in screen.grid))

    def test_empty_search_has_recovery_and_help_preserves_page(self):
        self.app.search = "nonexistent"
        screen = Display([], height=18, width=72)
        render(screen, Terminal, self.app, 0)
        self.assertTrue(any("No matches" in str(line) for line in screen.lines))
        self.app.search = ""
        self.app.view.rows = []
        self.app.view.empty = "No recorded runs yet."
        screen = Display([], height=18, width=72)
        render(screen, Terminal, self.app, 0)
        self.assertTrue(any("No recorded runs" in str(line) for line in screen.lines))
        with patch("stc_migration.interfaces.terminal_workspace.document") as inspector:
            run_workspace(Display([ord("?"), ord("q")]), Terminal, self.app)
        self.assertEqual(self.app.page, "Overview")
        help_text = inspector.call_args.args[3]
        self.assertIn("Enter: list those dashboards", help_text)
        self.assertIn("F3: what the last operation printed", help_text)

    def test_workflow_navigation_and_nested_run_return(self):
        from stc_migration.interfaces.terminal_workspace import NAV_PAGES

        self.assertEqual(
            NAV_PAGES[:5], ("Overview", "Inventory", "Pipeline", "Reviews", "Artifacts")
        )
        self.assertIn("Settings", NAV_PAGES)
        self.assertEqual(
            [r.key for r in self.app.view.rows],
            [
                "status:done",
                "status:running",
                "status:ready",
                "status:attention",
                "status:not_started",
            ],
        )
        # Tab to Runs, enter a run, then back to its list.
        screen = Display([Terminal.KEY_RIGHT, Terminal.KEY_RIGHT, 10, 27, ord("q")])
        run_workspace(screen, Terminal, self.app)
        self.assertEqual(self.app.page, "Pipeline")
        self.assertEqual(self.app.selected().key, "demo")
        self.assertFalse(self.app.back_stack)
        self.assertIsNone(self.app.job)

    def test_rejected_attempt_opens_retained_files(self):
        self.app.navigate("Pipeline")
        self.app.selected().data.update(status="needs_review", error="Unsupported aggregate")
        with patch.object(self.app, "start") as start:
            run_workspace(Display([ord("g"), 10, ord("q")]), Terminal, self.app)
        start.assert_not_called()
        self.assertEqual(self.app.page, "Artifacts")
        self.assertIn(["artifacts", "demo"], self.backend.calls)

    def test_utilities_return_to_run_and_details_offer_raw_data(self):
        self.app.navigate("Pipeline")
        self.app.run = "demo"
        self.app.navigate("Debug", nested=True)
        run_workspace(Display([Terminal.KEY_F1, 27, 272, 27, ord("q")]), Terminal, self.app)
        self.assertEqual(self.app.page, "Debug")
        self.assertEqual(self.app.nav_page(), "Pipeline")
        self.assertIn("Status: Pending", self.app.readable_detail())
        self.assertNotIn('"status":', self.app.readable_detail())
        with patch("stc_migration.interfaces.terminal_workspace.document") as viewer:
            run_workspace(Display([ord("d"), ord("q")]), Terminal, self.app)
        self.assertEqual(viewer.call_args.args[3], self.app.detail)
        self.assertIn("Raw data", viewer.call_args.args[2])

    def test_details_render_numeric_and_missing_status_values(self):
        self.app.navigate("Pipeline")
        self.app.detail = {
            "status": 200,
            "stages": [{"status": 0}, {"state": None}, {"status": "pending"}, {"state": False}],
        }
        # Odd recorded values must not break the step checklist.
        text = self.app.readable_detail()
        self.assertIn("Read the Tableau dashboard", text)
        self.assertIn("Needs attention", text)
        screen = Display([], height=32, width=130)
        render(screen, Terminal, self.app, 0)
        self.assertTrue(any("STEPS" in str(line) for line in screen.lines))

    def test_browsing_pages_immediately_queries_and_inspects_actual_records(self):
        for page, command in [
            ("Inventory", "list"),
            ("Pipeline", "runs"),
            ("Reviews", "reviews"),
            ("Artifacts", "artifacts"),
            ("Debug", "debug"),
        ]:
            self.app.navigate(page)
            self.assertTrue(self.app.view.rows, page)
            self.assertTrue(any(c[0] == command for c in self.backend.calls))
            self.assertIsNotNone(self.app.detail)
        self.assertIsNone(self.app.job)
        self.assertFalse(any(c[0] in ("run", "resume", "plan") for c in self.backend.calls))

    def test_inventory_selection_updates_details_without_a_submit_step(self):
        self.app.navigate("Inventory")
        self.assertEqual(self.app.detail["id"], "dashboard:1")
        self.app.move_row(1)
        self.assertEqual(self.app.detail["id"], "worksheet:2")
        self.assertEqual(self.backend.calls[-1], ["show", "worksheet:2"])

    def test_workbook_dashboard_worksheet_navigation_preserves_context_and_back(self):
        workbook = {
            "id": "workbook:1",
            "name": "Operations",
            "kind": "workbook",
            "state": "needs_review",
        }
        worksheet = {
            "id": "worksheet:1",
            "name": "Ticket count",
            "state": "needs_review",
            "reason": "Mosaic table binding missing",
        }
        dashboard = {
            "id": "dashboard:1",
            "name": "IT",
            "kind": "dashboard",
            "parent": "workbook:1",
            "state": "needs_review",
            "worksheet_migrations": [worksheet],
        }
        other = {**dashboard, "id": "dashboard:2", "parent": "workbook:2"}

        def query(args):
            if args[0] == "list":
                return [workbook] if args[-1] == "workbook" else [dashboard, other]
            if args[0] == "show":
                return {item["id"]: item for item in (workbook, dashboard, worksheet)}[args[1]]
            return self.backend.query(args)

        with patch.object(self.app, "query", side_effect=query):
            self.app.navigate("Inventory")
            self.app.search = "Operations"
            self.assertTrue(self.app.drill_inventory(self.app.selected()))
            self.assertEqual([row.key for row in self.app.view.rows], ["dashboard:1"])
            self.assertTrue(self.app.drill_inventory(self.app.selected()))
            self.assertEqual(self.app.selected().key, "worksheet:1")
            self.assertIn(worksheet["reason"], self.app.readable_detail())
            self.assertTrue(self.app.go_back())
            self.assertEqual(self.app.selected().key, "dashboard:1")
            self.assertTrue(self.app.go_back())
            self.assertEqual(self.app.search, "Operations")
            self.assertEqual(self.app.selected().key, "workbook:1")

    def test_native_dashboard_preview_gates_execution(self):
        from types import SimpleNamespace
        from stc_migration.interfaces.terminal_workspace import prepare_selected_dashboard

        screen = Display([])
        item = SimpleNamespace(data={"parent": "workbook:1", "name": "Service Impact Explorer"})
        plan = {
            "name": "demo",
            "source": "demo.twb",
            "dashboard": item.data["name"],
            "model_id": "test",
            "table": "network.incidents",
            "canvas": {"width": 1330, "height": 835},
            "charts": [],
            "actions": [
                {
                    "source_worksheet": "Downtime by region",
                    "targets": ["Incidents"],
                    "clear": "show_all",
                    "initial_member": "Central",
                }
            ],
            "steps": [{"key": "bind", "description": "Verify the model", "estimated_seconds": 8}],
        }
        with (
            patch.object(self.app, "query", side_effect=[{"path": "demo.twb"}, plan] * 2) as query,
            patch.object(self.app, "start") as start,
            patch("stc_migration.interfaces.terminal_workspace.edit_text", return_value="demo"),
            patch(
                "stc_migration.interfaces.terminal_workspace.document", side_effect=[False, True]
            ) as preview,
        ):
            prepare_selected_dashboard(screen, Terminal, self.app, item)
            start.assert_not_called()
            text = preview.call_args.args[-1]
            self.assertIn("2  Prepare the data in Mosaic  about 8 s", text)
            self.assertIn("– 4  Draw the charts  (not part of this run)", text)
            self.assertIn("Opens with Central selected", text)
            self.assertIn("Nothing is written to Strategy until you press Enter", text)
            prepare_selected_dashboard(screen, Terminal, self.app, item)
            start.assert_called_once_with(["run-zoned", "demo"])
            self.assertEqual(query.call_args.args[0][0], "plan-zoned")

    def test_unqualified_zoned_preview_does_not_offer_execution(self):
        from types import SimpleNamespace
        from stc_migration.interfaces.terminal_workspace import prepare_selected_dashboard

        item = SimpleNamespace(data={"parent": "workbook:1", "name": "Service Desk"})
        plan = {
            "name": "preview",
            "source": "demo.twb",
            "dashboard": "Service Desk",
            "status": "needs_review",
            "reason": "The proposed changes need live qualification.",
            "table": "ops.tickets",
            "model_id": "model",
            "canvas": {"width": 800, "height": 600},
            "charts": [],
            "actions": [],
            "steps": [],
            "qualification": {
                "parameters": [{"name": "Target hours", "default": 48, "values": [24, 48, 72]}],
                "metrics": [],
                "timestamp_month_axes": [],
            },
        }
        with (
            patch.object(self.app, "query", side_effect=[{"path": "demo.twb"}, plan]),
            patch.object(self.app, "start") as start,
            patch("stc_migration.interfaces.terminal_workspace.edit_text", return_value="preview"),
            patch(
                "stc_migration.interfaces.terminal_workspace.document", return_value=True
            ) as preview,
        ):
            prepare_selected_dashboard(Display([]), Terminal, self.app, item)
        self.assertFalse(preview.call_args.kwargs["execute"])
        self.assertIn(
            "! Selector Target hours: choices 24, 48, 72, starts at 48",
            preview.call_args.args[-1],
        )
        self.assertEqual(self.app.message, plan["reason"])
        start.assert_not_called()

    def test_failed_zoned_run_shows_logged_stage_reason(self):
        from types import SimpleNamespace

        reason = "Stage visuals stopped. See outputs/zoned_runs/demo/logs/visuals.log."
        job = SimpleNamespace(code=None, result=None, argv=["run-zoned", "demo"])

        def finish():
            job.code = 2
            job.result = {"name": "demo", "status": "failed", "reason": reason}
            return job.code

        job.poll = finish
        self.app.job = job
        with patch.object(self.app, "reload"):
            self.app.poll()
        self.assertIn(reason, self.app.message)
        self.assertIn("stopped", self.app.message)

    def test_worksheet_preview_plans_one_chart_within_the_dashboard(self):
        from types import SimpleNamespace

        from stc_migration.interfaces.terminal_workspace import prepare_selected_dashboard

        self.app.inventory_scope = [("workbook:1", "Demo"), ("dashboard:1", "Network")]
        worksheet = SimpleNamespace(data={"name": "Downtime by region"})
        plan = {
            "name": "solo",
            "source": "demo.twb",
            "worksheet": worksheet.data["name"],
            "dashboard": "Network",
            "model_id": "test",
            "table": "network.incidents",
            "canvas": {"width": 1200, "height": 800},
            "charts": [],
            "actions": [],
            "steps": [],
        }
        with (
            patch.object(
                self.app,
                "query",
                side_effect=[
                    {"name": "Network", "parent": "workbook:1"},
                    {"path": "demo.twb"},
                    plan,
                ],
            ) as query,
            patch.object(self.app, "start") as start,
            patch("stc_migration.interfaces.terminal_workspace.edit_text", return_value="solo"),
            patch("stc_migration.interfaces.terminal_workspace.document", return_value=True),
        ):
            prepare_selected_dashboard(Display([]), Terminal, self.app, worksheet, worksheet=True)
            self.assertEqual(
                query.call_args.args[0],
                [
                    "plan-zoned",
                    "--source",
                    "demo.twb",
                    "--dashboard",
                    "Network",
                    "--name",
                    "solo",
                    "--worksheet",
                    "Downtime by region",
                ],
            )
            start.assert_called_once_with(["run-zoned", "solo"])

    def test_workbook_form_confirms_before_starting_zoned_execution(self):
        from stc_migration.interfaces.terminal_workspace import action_form

        action = next(item for item in self.app.actions if item.command == "run-workbook")
        self.app.forms[action.command] = {
            **action.defaults(),
            "source": "demo.twb",
            "name": "telecom",
            "zoned": True,
        }
        command = action.arguments(self.app.forms[action.command])
        self.assertIn("--zoned", command)
        with (
            patch("stc_migration.interfaces.terminal_workspace.form", return_value=command),
            patch(
                "stc_migration.interfaces.terminal_workspace.document",
                side_effect=[False, True, True],
            ) as confirmation,
            patch(
                "stc_migration.interfaces.terminal_workspace.edit_text",
                side_effect=["telecom-typo", "telecom"],
            ),
            patch.object(self.app, "start") as start,
        ):
            # Declining the summary starts nothing.
            action_form(Display([]), Terminal, self.app, action.command)
            start.assert_not_called()
            # Enter alone is not enough: the typed run name must match.
            action_form(Display([]), Terminal, self.app, action.command)
            start.assert_not_called()
            self.assertIn("did not match", self.app.message)
            action_form(Display([]), Terminal, self.app, action.command)
            start.assert_called_once_with(command)
            summary = confirmation.call_args.args[3]
            self.assertIn("--zoned", summary)
            self.assertIn("Strategy project", summary)
            self.assertIn("Strategy host", summary)

    def test_search_filters_data_and_empty_page_is_descriptive(self):
        self.app.navigate("Inventory")
        self.app.search = "Network"
        self.assertEqual([r.key for r in self.app.visible_rows()], ["worksheet:2"])
        self.app.load_detail()
        self.assertEqual(self.app.detail["id"], "worksheet:2")
        self.app.search = "not present"
        self.app.load_detail()
        self.assertEqual(self.app.visible_rows(), [])
        self.assertIn("note", self.app.detail)

    def test_breakpoint_toggle_is_a_local_debug_configuration_action(self):
        self.app.navigate("Debug")
        self.app.toggle_breakpoint()
        self.assertEqual(self.backend.points, ["model"])
        self.app.toggle_breakpoint()
        self.assertEqual(self.backend.points, [])
        self.assertIsNone(self.app.job)

    def test_keyboard_tab_and_enter_open_data_without_a_command_form(self):
        # Open inventory from Overview, then navigate to evidence and read a file.
        screen = Display(
            [10, Terminal.KEY_RIGHT, Terminal.KEY_RIGHT, Terminal.KEY_RIGHT, 10, 27, ord("q")],
            height=32,
            width=130,
        )
        with patch(
            "stc_migration.interfaces.terminal_workspace.form",
            side_effect=AssertionError("Unexpected form"),
        ):
            self.assertEqual(run_workspace(screen, Terminal, self.app), 0)
        self.assertEqual(self.app.page, "Artifacts")
        self.assertEqual(self.app.run, "demo")
        self.assertTrue(any(c[0] == "inspect" for c in self.backend.calls))

    def test_resize_and_no_color_do_not_destroy_workspace(self):
        screen = Display([Terminal.KEY_RESIZE, ord("q")], height=10, width=40)
        self.assertEqual(run_workspace(screen, Terminal, self.app), 0)
        self.assertTrue(any("Resize" in str(line) for line in screen.lines))

    def test_raw_csi_arrow_is_navigation_rather_than_escape_exit(self):
        with patch.object(Terminal, "ungetch", create=True):
            screen = Display([27, ord("["), ord("C")])
            self.assertEqual(read_key(screen, Terminal), Terminal.KEY_RIGHT)
            screen = Display([27, *map(ord, "[15~")])
            self.assertEqual(read_key(screen, Terminal), Terminal.KEY_F5)

    def test_execution_is_an_explicit_job_and_does_not_block_navigation(self):
        with patch("stc_migration.interfaces.terminal_workspace.CommandJob") as job:
            job.return_value.code = None
            self.app.navigate("Debug")
            self.app.debug_action("step")
            job.assert_called_once_with(Path("."), ["debug", "demo", "step"])
            self.app.navigate("Inventory")
            self.assertEqual(self.app.detail["id"], "dashboard:1")
            self.app.debug_action("continue")
            self.assertEqual(job.call_count, 1)

    def test_missing_dependencies_are_rendered_as_checks(self):
        self.app.navigate("Tools")
        self.assertEqual(self.app.view.rows[0].key, "Python")

    def test_document_wrapping_preserves_values_and_handles_tiny_widths(self):
        self.assertTrue(lines_for({"formula": "COUNT([unique_key])"}, 12))
        self.assertTrue(lines_for("x" * 100, 1))


class JobTests(unittest.TestCase):
    def test_real_child_streams_output_and_returns_structured_result(self):
        with tempfile.TemporaryDirectory() as folder:
            job = CommandJob(
                folder,
                ["debug", "demo", "status"],
                command=[
                    sys.executable,
                    "-u",
                    "-c",
                    'print(\'MIGRATION_PROGRESS {"seconds":{"bind":15},"completed":[],'
                    '"active":"bind","label":"Bind model"}\'); '
                    'print(\'Stage progress\'); print(\'{"run":"demo","status":"ready"}\')',
                ],
            )
            deadline = time.monotonic() + 5
            while job.poll() is None and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(job.code, 0)
            self.assertEqual(job.result["run"], "demo")
            self.assertIn("Stage progress", job.lines)
            self.assertEqual(job.run_name, "demo")
            self.assertIn("Bind model", job.progress.label(time.monotonic(), 0))
            self.assertFalse(any(line.startswith("MIGRATION_PROGRESS") for line in job.lines))

    def test_interrupt_is_delivered_to_child_process_group(self):
        with tempfile.TemporaryDirectory() as folder:
            job = CommandJob(
                folder,
                ["debug", "demo", "continue"],
                command=[
                    sys.executable,
                    "-u",
                    "-c",
                    "import signal,time; signal.signal(signal.SIGINT,lambda *a:exit(130)); print('READY'); time.sleep(10)",
                ],
            )
            deadline = time.monotonic() + 5
            while "READY" not in job.lines and time.monotonic() < deadline:
                job.poll()
                time.sleep(0.01)
            self.assertIn("READY", job.lines)
            job.interrupt()
            while job.poll() is None and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(job.code, 130)


if __name__ == "__main__":
    unittest.main()


class SettingsPageTests(unittest.TestCase):
    def test_settings_page_hides_secrets_and_explains_read_only_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".env").write_text(
                "STRATEGY_PASSWORD=hunter2-secret\nSTRATEGY_PROJECT_ID=short\nPGDATABASE=stc_poc\n"
            )
            app = Workspace(Path(tmp), build_parser(), STATES, Backend(), color=False)
            app.navigate("Settings")
            rows = {row.key: row for row in app.view.rows}
            self.assertNotIn("hunter2", " ".join(" ".join(r.cells) for r in rows.values()))
            self.assertEqual(rows["STRATEGY_PASSWORD"].cells[1], "•••••••• (set)")
            self.assertTrue(rows["STRATEGY_PROJECT_ID"].cells[2].startswith("! "))
            app.row = list(rows).index("PGDATABASE")
            app.load_detail()
            self.assertIn("Read-only here", app.readable_detail())
            app.row = list(rows).index("STRATEGY_PASSWORD")
            app.load_detail()
            self.assertNotIn("hunter2", app.readable_detail())


class StatusBoardTests(unittest.TestCase):
    def test_board_and_lists_use_the_same_status(self):
        app = Workspace(Path("."), build_parser(), STATES, Backend(), color=False)
        app.navigate("Overview")
        counts = {row.key: row.cells[1] for row in app.view.rows}
        self.assertEqual(counts["status:attention"], "1")
        app.open_status("attention")
        self.assertEqual([row.cells[0] for row in app.view.rows], ["Finance"])
        self.assertEqual(app.view.rows[0].cells[2], "! Needs attention")


class ModelsConfirmationTests(unittest.TestCase):
    def test_upload_confirmation_names_no_warehouse_and_shows_the_upload(self):
        from types import SimpleNamespace

        from stc_migration.interfaces.terminal_workspace import models_apply_text, uploading

        self.assertTrue(uploading(["models", "--source", "a.twbx", "--serve-mode", "upload"]))
        self.assertTrue(uploading(["models", "--serve-mode=upload"]))
        self.assertFalse(uploading(["models", "--source", "upload", "--serve-mode", "live"]))
        result = {
            "folder": "outputs/uploads/store",
            "serve_mode": "upload",
            "tables": [
                {
                    "table": "sales",
                    "rows": 4,
                    "metrics": ["sales"],
                    "attributes": ["region"],
                    "cube_id": None,
                    "uploaded": False,
                    "upload_seconds": None,
                    "checked": None,
                    "groups": None,
                    "problem": None,
                }
            ],
        }
        with tempfile.TemporaryDirectory() as root:
            app = SimpleNamespace(root=Path(root), query=lambda argv: result)
            text = models_apply_text(
                app, ["models", "--source", "a.twbx", "--serve-mode", "upload"]
            )
        self.assertIn("uploads the workbook's extract tables", text)
        self.assertNotIn("Warehouse datasource", text)
        self.assertIn("sales: 4 rows; 1 metric(s), 1 attribute(s)", text)
        self.assertNotIn("The preview failed", text)
