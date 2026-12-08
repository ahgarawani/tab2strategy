"""Tableau's readings from its Desktop log, and translations without Tableau evidence."""

import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from stc_migration.adapters.strategy import operator_translations as ot
from stc_migration.adapters.tableau import query_log
from stc_migration.interfaces import supported

ROOT = Path(__file__).resolve().parents[1]
QUERY = 'SELECT "t"."agency" AS "agency", COUNT(1) AS "n" FROM "migration_contract"."nyc311_100" "t" GROUP BY 1'


def event(kind, query, rows=None):
    value = {"protocol-class": "postgres", "query": query}
    if rows is not None:
        value["rows"] = rows
    return json.dumps({"ts": "2026-12-08T10:00:00", "k": kind, "v": value})


class QueryLogTests(TestCase):
    def test_only_the_workbook_tables_select_statements_once_each(self):
        lines = [
            event("begin-query", QUERY),
            event("end-query", QUERY, 12),
            event("end-query", QUERY.replace("COUNT(1)", "COUNT(*)"), 12),
            event("end-query", "SELECT 1 FROM pg_catalog.pg_class", 1),
            event("end-query", 'SELECT * FROM "other"."table"', 1),
            event("log", QUERY),
            "not json",
            json.dumps(["a list"]),
        ]
        found = query_log.queries(lines, ["migration_contract.nyc311_100"])
        self.assertEqual([f["logged_rows"] for f in found], [12, 12])
        self.assertEqual(found[0]["sql"], QUERY)

    def test_only_single_read_only_statements_are_replayed(self):
        self.assertTrue(query_log.safe(QUERY))
        self.assertTrue(query_log.safe("WITH x AS (SELECT 1) SELECT * FROM x;"))
        for query in (
            "SELECT 1; DROP TABLE x",
            "DELETE FROM x",
            "SELECT pg_sleep(10)",
            "WITH d AS (DELETE FROM x RETURNING *) SELECT * FROM d",
            "SELECT set_config('a', 'b', false)",
        ):
            with self.subTest(query):
                self.assertFalse(query_log.safe(query))

    def test_replay_compares_with_the_logged_row_count(self):
        items = [
            {"sql": QUERY, "logged_rows": 2, "logged_at": None},
            {"sql": QUERY, "logged_rows": 3, "logged_at": None},
            {"sql": QUERY, "logged_rows": None, "logged_at": None},
            {"sql": "DROP TABLE x", "logged_rows": 1, "logged_at": None},
        ]
        readings = query_log.replay(
            lambda sql, limit: (["agency", "n"], [("A", 1), ("B", None)], 2), items
        )
        self.assertEqual([r["matches_log"] for r in readings], [True, False, None, None])
        self.assertEqual(readings[0]["rows"], [["A", "1"], ["B", None]])
        self.assertIn("skipped", readings[3])


class ProvisionalTranslationTests(TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "rules/metric_translations.json"
        patcher = patch.object(ot, "PATH", self.path)
        patcher.start()
        self.addCleanup(patcher.stop)
        text = (ROOT / "examples/requests/requests.twb").read_text(encoding="utf-8")
        calculation = (
            "<column caption='Double count' datatype='real' name='[Calculation_1]' "
            "role='measure' type='quantitative'><calculation class='tableau' "
            "formula='COUNT([unique_key]) * 2' /></column>"
        )
        at = text.index("<column ", text.index("<datasource ", text.index("<datasources>")))
        self.workbook = self.root / "w.twb"
        self.workbook.write_text(text[:at] + calculation + text[at:], encoding="utf-8")

    def run_cli(self, *args):
        from stc_migration.interfaces.control_cli import main

        out = io.StringIO()
        with redirect_stdout(out):
            code = main(
                [
                    "--json",
                    "translate",
                    "--source",
                    str(self.workbook),
                    "--metric",
                    "Double count",
                    "--strategy",
                    "Count({unique_key}) * 2",
                    "--sql",
                    "COUNT({unique_key}) * 2",
                    *args,
                ],
                self.root,
            )
        return code, json.loads(out.getvalue())

    def test_no_tableau_evidence_saves_a_provisional_translation(self):
        code, data = self.run_cli("--save", "--reviewed-by", "T", "--reason", "R")
        self.assertEqual(code, 1)
        self.assertIn("--evidence none", data["messages"][-1])
        code, data = self.run_cli(
            "--evidence", "none", "--save", "--reviewed-by", "T", "--reason", "R"
        )
        self.assertEqual((code, data["saved"]), (0, "double_count"))
        (saved,) = ot.load(self.path).values()
        self.assertEqual((saved["evidence"], saved["provisional"]), ("none", True))
        rows = [r for r in supported.supported(self.root, "mosaic") if r["key"] == "double_count"]
        self.assertEqual(rows[0]["status"], "provisional")
