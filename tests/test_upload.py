import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from stc_migration.adapters.strategy import upload as uploads
from stc_migration.interfaces import uploaded_models

TABLE = {
    "file": "Data/Extracts/store.hyper",
    "hyper_schema": "Extract",
    "hyper_table": "Extract",
    "table": "sales",
    "rows": 4,
    "columns": [
        {"remote": "Region", "name": "region", "hyper_type": "TEXT"},
        {"remote": "Channel", "name": "channel", "hyper_type": "VARCHAR"},
        {"remote": "Order Date", "name": "order_date", "hyper_type": "DATE"},
        {"remote": "Sales", "name": "sales", "hyper_type": "DOUBLE"},
        {"remote": "Units", "name": "units", "hyper_type": "BIG_INT"},
        {"remote": "Store Latitude", "name": "store_latitude", "hyper_type": "DOUBLE"},
    ],
}

FRAME = pd.DataFrame(
    {
        "region": ["East", "East", "West", "West"],
        "channel": ["Web", "Shop", "Web", None],
        "order_date": pd.to_datetime(["2022-01-01"] * 4),
        "sales": [1.5, 2.0, 3.0, 4.5],
        "units": [1.0, 2.0, 3.0, 4.0],
        "store_latitude": [51.5, 51.5, 40.7, 40.7],
    }
)


class PlanTests(unittest.TestCase):
    def test_numbers_are_metrics_except_coordinates(self):
        plan = uploads.make_plan(TABLE, "a" * 64, "F" * 32, "Store")
        roles = {c["name"]: c["role"] for c in plan["columns"]}
        self.assertEqual(roles["sales"], "metric")
        self.assertEqual(roles["units"], "metric")
        self.assertEqual(roles["store_latitude"], "attribute")
        self.assertEqual(roles["region"], "attribute")
        self.assertEqual(roles["order_date"], "attribute")

    def test_fingerprint_leaves_out_the_folder(self):
        # The preview plans without contacting Strategy, so without a folder.
        offline = uploads.make_plan(TABLE, "a" * 64, None, "Store")
        applied = uploads.make_plan(TABLE, "a" * 64, "F" * 32, "Store")
        self.assertEqual(offline["plan_sha256"], applied["plan_sha256"])
        self.assertEqual(applied["folder_id"], "F" * 32)
        self.assertIn(applied["plan_sha256"][:8], applied["name"])
        changed = uploads.make_plan(TABLE, "b" * 64, None, "Store")
        self.assertNotEqual(changed["plan_sha256"], offline["plan_sha256"])


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.plan = uploads.make_plan(TABLE, "a" * 64, None, "Store")

    def test_groups_are_complete_text_columns_with_fewest_values(self):
        # channel has an empty value and order_date is a date: neither is chosen.
        self.assertEqual(uploads.choose_groups(FRAME, self.plan), ["region"])
        self.assertEqual(uploads.choose_groups(FRAME, self.plan, ["channel"]), ["channel"])
        with self.assertRaises(ValueError):
            uploads.choose_groups(FRAME, self.plan, ["sales"])

    def test_totals_match_and_differences_are_reported(self):
        expected = uploads.expected_totals(FRAME, ["sales", "units"], "region")
        self.assertEqual(expected["East"], {"sales": 3.5, "units": 3.0})
        same = uploads.compare_totals(expected, expected, ["sales", "units"])
        self.assertEqual((same["mismatches"], same["group_differences"]), ({}, []))
        actual = {
            "East": {"sales": 3.5, "units": 3.0},
            "North": {"sales": 1.0, "units": 1.0},
        }
        wrong = dict(actual, East={"sales": 3.4, "units": 3.0})
        report = uploads.compare_totals(wrong, expected, ["sales", "units"])
        self.assertEqual(report["mismatches"], {"East": ["sales"]})
        self.assertEqual(report["group_differences"], ["North", "West"])


class ResumeTests(unittest.TestCase):
    def setUp(self):
        self.plan = uploads.make_plan(TABLE, "a" * 64, "F" * 32, "Store")

    def run_table(self, output, state=None):
        from stc_migration.adapters.workers import upload_extract as worker

        if state is not None:
            output.mkdir(parents=True, exist_ok=True)
            (output / "plan.json").write_text(json.dumps(self.plan))
            (output / "upload.json").write_text(json.dumps(state))
        totals = uploads.expected_totals(FRAME, ["sales", "units"], "region")

        def fake_upload(conn, frame, plan, state, record, progress):
            if not state.get("cube_id"):
                record("C" * 32)
            return state["cube_id"]

        with (
            patch.object(uploads, "extract_frame", return_value=FRAME),
            patch.object(uploads, "upload", side_effect=fake_upload) as pushed,
            patch.object(uploads, "loaded", return_value=(True, {"size": 10})),
            patch.object(uploads, "cube_totals", return_value=totals),
            patch("mstrio.project_objects.datasets.list_super_cubes", return_value=[]),
        ):
            state, report = worker.upload_table(
                None, None, self.plan, output, progress=lambda m: None
            )
        return pushed, state, report

    def test_new_table_is_uploaded_then_checked(self):
        with tempfile.TemporaryDirectory() as d:
            pushed, state, report = self.run_table(Path(d) / "sales")
            pushed.assert_called_once()
            self.assertEqual(state["cube_id"], "C" * 32)
            self.assertTrue(state["uploaded"] and state["published"])
            self.assertTrue(report["passed"])
            self.assertEqual(report["groups"], ["region"])

    def test_uploaded_table_is_only_checked_again(self):
        with tempfile.TemporaryDirectory() as d:
            done = {"plan_sha256": self.plan["plan_sha256"], "cube_id": "D" * 32, "uploaded": True}
            pushed, state, report = self.run_table(Path(d) / "sales", done)
            pushed.assert_not_called()
            self.assertEqual(report["cube_id"], "D" * 32)

    def test_stopped_upload_is_sent_again_into_its_dataset(self):
        with tempfile.TemporaryDirectory() as d:
            started = {"plan_sha256": self.plan["plan_sha256"], "cube_id": "D" * 32}
            pushed, state, _ = self.run_table(Path(d) / "sales", started)
            pushed.assert_called_once()
            # Sent into the dataset it started, which stays recorded.
            self.assertEqual(state["cube_id"], "D" * 32)
            self.assertTrue(state["uploaded"])

    def test_record_of_another_plan_is_refused(self):
        from stc_migration.adapters.workers import upload_extract as worker

        with tempfile.TemporaryDirectory() as d:
            output = Path(d) / "sales"
            output.mkdir()
            other = dict(self.plan, plan_sha256="0" * 64)
            (output / "plan.json").write_text(json.dumps(other))
            with self.assertRaises(ValueError):
                worker.upload_table(None, None, self.plan, output, progress=lambda m: None)


class UploadTests(unittest.TestCase):
    def test_dataset_is_recorded_before_rows_and_a_failed_push_is_retried(self):
        events = []

        class Cube:
            pushes = 0

            def __init__(self, connection, id=None, name=None, progress_bar=True):
                self.id = id or "N" * 32

            def add_table(self, **kwargs):
                pass

            def create(self, **kwargs):
                events.append(("create", kwargs["auto_upload"]))

            def update(self, **kwargs):
                Cube.pushes += 1
                events.append(("push", self.id))
                if Cube.pushes == 1:
                    raise ConnectionError("write timed out")

        plan = uploads.make_plan(TABLE, "a" * 64, "F" * 32, "Store")
        state = {}

        def record(cube_id):
            events.append(("record", cube_id))
            state["cube_id"] = cube_id

        with patch("mstrio.project_objects.datasets.SuperCube", Cube):
            uploads.upload(None, FRAME, plan, state, record, progress=lambda m: None)
        self.assertEqual(
            events,
            [("create", False), ("record", "N" * 32), ("push", "N" * 32), ("push", "N" * 32)],
        )


class InterfaceTests(unittest.TestCase):
    def entry(self, **changes):
        entry = {
            "table": "sales",
            "rows": 4,
            "metrics": ["sales", "units"],
            "attributes": ["region"],
            "cube_id": None,
            "uploaded": False,
            "upload_seconds": None,
            "checked": None,
            "groups": None,
            "problem": None,
        }
        entry.update(changes)
        return entry

    def test_steps_upload_only_what_is_not_checked(self):
        result = {
            "folder": "outputs/uploads/store",
            "tables": [
                self.entry(),
                self.entry(table="done", checked=True),
                self.entry(table="refused", problem="another plan"),
            ],
        }
        [(worker, arguments)] = uploaded_models.steps(result, "store.twbx", ["region"])
        self.assertEqual(worker, "upload_extract")
        self.assertEqual(arguments.count("--table"), 1)
        self.assertIn("sales", arguments)
        self.assertEqual(arguments[-2:], ["--group", "region"])
        done = {"folder": "x", "tables": [self.entry(checked=True)]}
        self.assertEqual(uploaded_models.steps(done, "store.twbx"), [])

    def test_preview_lines_say_what_happened(self):
        result = {
            "folder": "outputs/uploads/store",
            "tables": [
                self.entry(),
                self.entry(
                    table="b",
                    cube_id="C" * 32,
                    uploaded=True,
                    checked=True,
                    upload_seconds=375,
                    groups=["region"],
                ),
            ],
        }
        text = "\n".join(uploaded_models.preview_lines(result))
        self.assertIn("Not uploaded yet.", text)
        self.assertIn("Uploaded in 375s", text)
        self.assertIn("--apply", text)

    def test_models_command_offers_upload(self):
        from stc_migration.interfaces import control_cli

        parser = control_cli.build_parser() if hasattr(control_cli, "build_parser") else None
        if parser is None:
            self.skipTest("parser builder not exposed")
        args = parser.parse_args(["models", "--source", "x.twbx", "--serve-mode", "upload"])
        self.assertEqual(args.serve_mode, "upload")


if __name__ == "__main__":
    unittest.main()
