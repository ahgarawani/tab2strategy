"""Offline orchestration tests; adapters do not represent real vendor execution."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from stc_migration.interfaces.console import Console
from stc_migration.interfaces.control_cli import main
from stc_migration.bootstrap import Pipeline
from stc_migration.domain.errors import PipelineError
from stc_migration.adapters.evidence.run_store import read, write
from stc_migration.bootstrap import Debugger
from test_control_cli import fixture


class DebugTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        source = self.root / "lab.twb"
        fixture(source)
        export = self.root / "ref.tsv"
        export.write_text("Agency\tRequests\nA\t2\n")
        self.calls = []
        self.failure = None
        self.pause_on = None

        def runner(command, log, progress):
            script = command[2].rsplit(".", 1)[-1] + ".py"
            self.calls.append(command)
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text("adapter test only\n")
            if self.pause_on == script:
                self.debug.pause("lab")
            return 7 if script == self.failure else 0

        self.pipeline = Pipeline(
            self.root, Console(self.root, stream=io.StringIO(), error_stream=io.StringIO()), runner
        )
        self.pipeline.plan(source, "lab", tableau_export=export)
        self.debug = Debugger(self.pipeline)

    def tearDown(self):
        self.tmp.cleanup()

    def test_step_runs_exactly_one_stage_and_saves_before_after(self):
        result = self.debug.execute("lab")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(result["next_stage"], "model-check")
        self.assertEqual([s["phase"] for s in result["snapshots"]], ["before", "after"])
        self.assertEqual(result["status"], "awaiting_next_stage")

    def test_checkpoint_is_local_and_replays_source_objects_before_deployment(self):
        state = self.debug.checkpoint("lab")
        self.assertEqual(self.calls, [])
        self.assertEqual(state["snapshots"][0]["phase"], "checkpoint")
        view = self.debug.replay("lab", object_id="Requests")
        self.assertTrue(
            any(v["path"] == "extraction/workbook_ir.json" for v in view["object"]["views"])
        )

    def test_pause_also_stops_normal_run_and_resume_consumes_it(self):
        self.pause_on = "deploy_mosaic.py"
        state = self.pipeline.run("lab")
        self.assertEqual(state["status"], "debug_paused")
        self.assertEqual(len(self.calls), 1)
        self.pause_on = None
        state = self.pipeline.run("lab")
        self.assertEqual(state["status"], "succeeded")
        self.assertEqual(len(self.calls), 5)

    def test_second_writer_cannot_consume_a_pause_request(self):
        from stc_migration.adapters.evidence.run_store import locked

        self.debug.pause("lab")
        request = self.pipeline.folder("lab") / "debug/pause-request.json"
        with locked(self.pipeline.folder("lab")):
            with self.assertRaisesRegex(PipelineError, "Another process"):
                self.debug.execute("lab", "continue")
        self.assertTrue(request.exists())
        self.assertEqual(self.calls, [])

    def test_current_source_fork_keeps_the_original_inventory_identity(self):
        spec = self.pipeline.load("lab")[1]
        self.debug.fork("lab", "same-revision")
        self.assertEqual(
            self.pipeline.load("same-revision")[1]["source_original"], spec["source_original"]
        )

    def test_continue_stops_before_breakpoint_and_consumes_pause_once(self):
        self.debug.breakpoints("lab", ["dashboard", "visual"])
        state = self.debug.execute("lab", "continue")
        self.assertEqual(state["status"], "debug_paused")
        self.assertEqual(len(self.calls), 2)
        state = self.debug.execute("lab", "continue")
        self.assertEqual(state["status"], "debug_paused")
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(state["next_stage"], "visual")
        state = self.debug.execute("lab", "continue")
        self.assertEqual(state["status"], "succeeded")
        self.assertEqual(len(self.calls), 5)

    def test_pause_requested_while_running_takes_effect_at_next_boundary(self):
        self.pause_on = "deploy_mosaic.py"
        state = self.debug.execute("lab", "continue")
        self.assertEqual(state["status"], "debug_paused")
        self.assertEqual(state["next_stage"], "model-check")
        self.assertEqual(len(self.calls), 1)

    def test_replay_uses_immutable_blobs_not_current_artifacts(self):
        self.debug.execute("lab")
        folder = self.pipeline.folder("lab")
        saved = self.debug.replay("lab", snapshot=2, artifact="extraction/workbook_ir.json")[
            "artifact"
        ]
        write(folder / "extraction/workbook_ir.json", {"tampered": True})
        replay = self.debug.replay("lab", snapshot=2, artifact="extraction/workbook_ir.json")
        self.assertEqual(replay["artifact"], saved)
        self.assertNotIn("tampered", replay["artifact"])
        self.assertEqual(len(self.calls), 1)
        view = self.debug.replay("lab", object_id="Requests by Agency")
        self.assertTrue(view["object"]["views"])

    def test_replay_rejects_corrupt_blobs_and_path_escape(self):
        self.debug.execute("lab")
        data = self.debug.replay("lab", snapshot=2)["snapshots"][0]
        entry = data["artifacts"]["spec.json"]
        blob = self.pipeline.folder("lab") / "debug/blobs" / entry["sha256"]
        blob.write_text("{}")
        with self.assertRaisesRegex(PipelineError, "integrity"):
            self.debug.replay("lab", snapshot=2, artifact="spec.json")
        with self.assertRaisesRegex(PipelineError, "not present"):
            self.debug.replay("lab", snapshot=2, artifact="../../.env")

    def test_rerun_check_invalidates_downstream_and_never_publishes(self):
        self.debug.execute("lab", "continue")
        state = self.debug.execute("lab", "rerun", "model-check")
        self.assertEqual(len(self.calls), 6)
        self.assertEqual(state["next_stage"], "dashboard")
        self.assertTrue(all(s["status"] == "pending" for s in state["stages"][3:]))
        self.assertTrue(all("finished_at" not in s for s in state["stages"][3:]))
        state = self.debug.execute("lab", "continue")
        self.debug.execute("lab", "rerun", "dashboard-check")
        self.assertNotIn("--publish-to-own-library", self.calls[-1])
        self.assertFalse(self.pipeline.state("lab")["full_migration_verified"])

    def test_writing_rerun_needs_explicit_flag_and_preserves_journals(self):
        self.debug.execute("lab", "continue")
        folder = self.pipeline.folder("lab")
        target = folder / "dashboard/dashboard.json"
        write(target, {"dashboard_id": "A" * 32, "steps": [{"status": "received"}]})
        with self.assertRaisesRegex(PipelineError, "allow-writes"):
            self.debug.execute("lab", "rerun", "dashboard")
        self.debug.execute("lab", "rerun", "dashboard", True)
        self.assertEqual(read(target)["dashboard_id"], "A" * 32)
        self.assertEqual(len(self.calls), 6)

    def test_rerun_cannot_skip_failed_prerequisites(self):
        with self.assertRaisesRegex(PipelineError, "Earlier stages"):
            self.debug.execute("lab", "rerun", "visual", True)
        self.assertEqual(self.calls, [])

    def test_failure_snapshot_and_retry_preserve_attempt_history(self):
        self.failure = "deploy_mosaic.py"
        with self.assertRaises(PipelineError):
            self.debug.execute("lab")
        self.assertEqual(self.debug.status("lab")["snapshots"][-1]["phase"], "failed")
        self.failure = None
        self.debug.execute("lab")
        stage = self.pipeline.state("lab")["stages"][1]
        self.assertEqual(stage["attempt_history"][0]["exit_code"], 7)

    def test_fork_is_offline_uses_pinned_inputs_and_new_journals(self):
        original = self.pipeline.load("lab")[1]
        Path(original["source_original"]).write_text("changed original")
        state = self.debug.fork("lab", "forked")
        self.assertEqual(state["status"], "ready")
        self.assertEqual(self.calls, [])
        self.assertFalse((self.pipeline.folder("forked") / "dashboard/dashboard.json").exists())
        self.assertEqual(
            read(self.pipeline.folder("forked") / "debug/fork.json")["parent_run"], "lab"
        )
        self.pipeline.verify_inputs(self.pipeline.load("forked")[1])

    def test_breakpoints_are_route_valid_and_cli_status_is_json(self):
        with self.assertRaisesRegex(PipelineError, "Breakpoints"):
            self.debug.breakpoints("lab", ["extract"])
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(["debug", "lab", "--json"], self.root)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue())["next_stage"], "model")

    def test_no_historical_values_are_invented_for_older_runs(self):
        replay = self.debug.replay("lab")
        self.assertEqual(replay["snapshots"], [])
        self.assertIn("cannot be reconstructed", replay["note"])

    def test_secret_values_are_removed_from_contexts_and_blob_contents(self):
        (self.root / ".env").write_text("STRATEGY_PASSWORD=example-local-secret\n")
        with patch.dict("os.environ", {"STRATEGY_PASSWORD": "example-local-secret"}):
            self.pipeline.console = Console(
                self.root, stream=io.StringIO(), error_stream=io.StringIO()
            )
            self.debug = Debugger(self.pipeline)
            write(
                self.pipeline.folder("lab") / "diagnostic.json",
                {"password": "example-local-secret", "detail": "example-local-secret failed"},
            )
            self.debug.execute("lab")
            replay = self.debug.replay("lab", snapshot=2, artifact="diagnostic.json")
        self.assertNotIn("example-local-secret", json.dumps(replay))
        self.assertEqual(replay["artifact"]["password"], "<redacted>")


if __name__ == "__main__":
    unittest.main()
