"""Operator translations: checked text, Tableau values, and their use by Mosaic models."""

import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from stc_migration.adapters.strategy import operator_translations as ot
from stc_migration.adapters.strategy.onboarded_metrics import lower
from stc_migration.interfaces import supported

ROOT = Path(__file__).resolve().parents[1]
FORMULA = 'AVG(DATEDIFF("hour", [opened_at], [resolved_at]))'
COLUMNS = {"opened_at": "datetime", "resolved_at": "datetime"}


def field(name, formula=None, datatype="datetime", caption=None):
    return SimpleNamespace(
        id=name,
        caption=caption or name,
        source_name=f"[{name}]",
        datatype=datatype,
        datasource_id="ds",
        formula=formula,
    )


WORKBOOK = SimpleNamespace(
    fields=[
        field("opened_at"),
        field("resolved_at"),
        field("priority", datatype="string"),
        field("hours", FORMULA, "real", "Mean resolution (hrs)"),
        field("late", "SUM([hours])", "real"),
        field("target", "AVG([opened_at]) <= [Parameters].[Target]", "real"),
    ]
)
ATTRIBUTES = {c: {"name": "src_" + c, "column": c, "datatype": t} for c, t in COLUMNS.items()}
SAVED = {
    "id": "mean_resolution_hrs",
    "name": "Mean resolution (hrs)",
    "tableau_formula": FORMULA,
    "formula_sha256": ot.key(FORMULA),
    "columns": COLUMNS,
    "strategy": "Avg(Hours({opened_at}, {resolved_at}))",
    "sql": "AVG(EXTRACT(EPOCH FROM ({resolved_at} - {opened_at})) / 3600.0)",
    "type": "decimal",
    "examples": [{"where": {}, "tableau": "60.5", "warehouse": "60.51"}],
    "reviewed_by": "Tester",
    "reason": "Test",
    "added": "2026-12-08",
    "first_workbook": "test.twb",
}


class TranslationTextTests(TestCase):
    def test_columns_are_the_physical_fields_the_calculation_reads(self):
        self.assertEqual(ot.columns_of(WORKBOOK.fields[3], WORKBOOK), COLUMNS)

    def test_parameters_and_other_calculations_are_refused(self):
        with self.assertRaisesRegex(ValueError, "parameter"):
            ot.columns_of(WORKBOOK.fields[5], WORKBOOK)
        with self.assertRaisesRegex(ValueError, "another calculation"):
            ot.columns_of(WORKBOOK.fields[4], WORKBOOK)

    def test_text_that_could_do_more_than_one_number_is_refused(self):
        good = ot.check_text(SAVED["strategy"], SAVED["sql"], COLUMNS)
        self.assertEqual(good, [])
        for sql in (
            "AVG(1); DROP TABLE x",
            'AVG("opened_at")',
            "AVG({ticket_id})",
            "(SELECT MAX(x) FROM other)",
            "AVG({opened_at}) -- note",
            "AVG(%s)",
        ):
            with self.subTest(sql):
                self.assertTrue(ot.check_text(SAVED["strategy"], sql, COLUMNS))

    def test_examples_parse_and_match_at_tableau_precision(self):
        self.assertEqual(
            ot.parse_example("priority=P1&opened_at=2026-01-01:1,234.5", {"priority", "opened_at"}),
            {"where": {"priority": "P1", "opened_at": "2026-01-01"}, "tableau": "1234.5"},
        )
        with self.assertRaises(ValueError):
            ot.parse_example("nope=1:2", {"priority"})
        with self.assertRaises(ValueError):
            ot.parse_example(":many", {"priority"})
        self.assertTrue(ot.matches("60.5133", "60.5"))
        self.assertTrue(ot.matches(60.45, "60.5"))
        self.assertFalse(ot.matches("60.56", "60.5"))
        self.assertFalse(ot.matches(None, "0"))
        self.assertTrue(ot.matches(12, "12"))

    def test_examples_run_one_filtered_query_each(self):
        seen = []

        def evaluate(query, params):
            seen.append((query.as_string(None), params))
            return 60.51

        results = ot.check_examples(
            evaluate,
            "itops.service_tickets",
            SAVED["sql"],
            [{"where": {}, "tableau": "60.5"}, {"where": {"priority": "P1"}, "tableau": "1"}],
        )
        self.assertEqual([r["passed"] for r in results], [True, False])
        self.assertIn('"itops"."service_tickets"', seen[0][0])
        self.assertIn('"resolved_at"', seen[0][0])
        self.assertIn('CAST("priority" AS text) = %s', seen[1][0])
        self.assertEqual(seen[1][1], ["P1"])


class TranslationUseTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.path = Path(self.tmp.name) / "rules/metric_translations.json"
        patcher = patch.object(ot, "PATH", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_lower_uses_a_saved_translation_for_the_same_text_only(self):
        with self.assertRaisesRegex(ValueError, "No supported expression rule"):
            lower(FORMULA, ATTRIBUTES)
        ot.save({SAVED["formula_sha256"]: SAVED})
        formula, reference, datatype, params = lower(
            '  AVG(DATEDIFF("hour",  [opened_at], [resolved_at]))', ATTRIBUTES
        )
        self.assertEqual(formula, "Avg(Hours([src_opened_at]@ID, [src_resolved_at]@ID))")
        self.assertIn('"resolved_at" - "opened_at"', reference)
        self.assertEqual((datatype["type"], params), ("numeric", ()))
        with self.assertRaisesRegex(ValueError, "No supported expression rule"):
            lower(FORMULA.replace("hour", "day"), ATTRIBUTES)

    def test_a_column_of_another_type_is_refused(self):
        ot.save({SAVED["formula_sha256"]: SAVED})
        changed = {**ATTRIBUTES, "opened_at": {**ATTRIBUTES["opened_at"], "datatype": "date"}}
        with self.assertRaisesRegex(ValueError, "expects opened_at as datetime"):
            lower(FORMULA, changed)

    def test_the_supported_list_shows_translations(self):
        ot.save({SAVED["formula_sha256"]: SAVED})
        with TemporaryDirectory() as tmp:
            rows = supported.supported(Path(tmp), "mosaic")
        (row,) = [r for r in rows if r["area"] == "mosaic-operator"]
        self.assertEqual((row["key"], row["status"]), ("mean_resolution_hrs", "operator"))
        self.assertIn("Reviewed by Tester", row["needs"])


class TranslateCommandTests(TestCase):
    """./migrate translate on the tracked example workbook, with a fake warehouse."""

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.path = self.root / "rules/metric_translations.json"
        self.addCleanup(self.tmp.cleanup)
        for target, value in (
            (ot, "PATH"),
            ("stc_migration.interfaces.mosaic_models.warehouse_evaluator", None),
        ):
            if target is ot:
                patcher = patch.object(ot, "PATH", self.path)
            else:
                patcher = patch(target, return_value=lambda query, params: 41)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.workbook = self.root / "w.twb"
        text = (ROOT / "examples/requests/requests.twb").read_text(encoding="utf-8")
        # Add a calculation no built-in rule converts.
        calculation = (
            "<column caption='Late share' datatype='real' name='[Calculation_1]' "
            "role='measure' type='quantitative'><calculation class='tableau' "
            "formula='COUNT([unique_key]) * 2' /></column>"
        )
        marker = "<column "
        at = text.index(marker, text.index("<datasource ", text.index("<datasources>")))
        self.workbook.write_text(text[:at] + calculation + text[at:], encoding="utf-8")

    def run_cli(self, *args):
        from stc_migration.interfaces.control_cli import main

        out = io.StringIO()
        with redirect_stdout(out):
            code = main(["--json", "translate", "--source", str(self.workbook), *args], self.root)
        return code, json.loads(out.getvalue())

    def test_check_then_save(self):
        base = (
            "--metric",
            "Late share",
            "--strategy",
            "Count({unique_key}) * 2",
            "--sql",
            "COUNT({unique_key}) * 2",
        )
        code, data = self.run_cli(*base, "--example", ":41")
        self.assertEqual(code, 0)
        self.assertTrue(data["examples"][0]["passed"])
        self.assertFalse(self.path.exists())
        code, data = self.run_cli(
            *base, "--example", ":40", "--save", "--reviewed-by", "T", "--reason", "R"
        )
        self.assertEqual(code, 1)
        self.assertFalse(self.path.exists())
        code, data = self.run_cli(*base, "--example", ":41", "--save")
        self.assertEqual(code, 1)
        self.assertIn("--reviewed-by and --reason are missing", data["messages"][-1])
        code, data = self.run_cli(
            *base, "--example", ":41", "--save", "--reviewed-by", "T", "--reason", "R"
        )
        self.assertEqual((code, data["saved"]), (0, "late_share"))
        (saved,) = ot.load(self.path).values()
        self.assertEqual(saved["columns"], {"unique_key": "string"})
        self.assertEqual(saved["examples"], [{"where": {}, "tableau": "41", "warehouse": "41"}])
        code, data = self.run_cli(
            *base, "--example", ":41", "--save", "--reviewed-by", "T", "--reason", "R"
        )
        self.assertEqual((code, data["existing"]), (1, "late_share"))
