"""The shipped examples behave as the tutorial (docs/tutorial.md) describes.

Runs offline: planning only reads files. A fake stage runner stands in for
Strategy, so nothing is created anywhere.
"""

import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from stc_migration.bootstrap import Pipeline
from stc_migration.interfaces.console import Console

REPO = Path(__file__).resolve().parents[1]

# Values in the genuine Tableau export, examples/requests/requests_by_agency.tsv.
EXPECTED_REQUESTS = {
    "__COUNT_NULL__": 0,
    "__COUNT_OTHER__": 1,
    "DFTA": 1,
    "DOB": 6,
    "DOT": 29,
    "DSNY": 42,
    "EDC": 3,
    "HPD": 2,
    "NYPD": 19,
}


class ExampleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        shutil.copytree(REPO / "examples", self.root / "examples")
        shutil.copytree(REPO / "config", self.root / "config")
        console = Console(self.root, stream=io.StringIO(), error_stream=io.StringIO())
        self.stage_calls = []
        self.pipeline = Pipeline(self.root, console, lambda *call: self.stage_calls.append(call))

    def tearDown(self):
        self.temp.cleanup()

    def test_requests_example_plans_offline_and_is_ready(self):
        state = self.pipeline.plan(
            self.root / "examples/requests/requests.twb",
            "requests-tutorial",
            validation=self.root / "examples/requests/validation.json",
        )
        self.assertEqual(state["status"], "ready")
        self.assertEqual(self.stage_calls, [], "planning must not run any stage")

    def test_requests_export_holds_the_documented_values(self):
        text = (REPO / "examples/requests/requests_by_agency.tsv").read_text(encoding="utf-8-sig")
        rows = [line.split("\t") for line in text.splitlines()[1:] if line]
        self.assertEqual({agency: int(value) for agency, value in rows}, EXPECTED_REQUESTS)

    def test_unsupported_calculation_is_routed_to_review(self):
        with self.assertRaisesRegex(ValueError, "no verified aggregate rule"):
            self.pipeline.plan(self.root / "examples/exercises/double_requests.twb", "double")
        journal = json.loads((self.root / "outputs/runs/double/run.json").read_text())
        self.assertEqual(journal["status"], "needs_review")

    def test_supported_exercise_waits_for_a_tableau_reference(self):
        state = self.pipeline.plan(
            self.root / "examples/exercises/categorized_requests.twb", "categorized"
        )
        self.assertEqual(state["status"], "needs_reference")


if __name__ == "__main__":
    unittest.main()
