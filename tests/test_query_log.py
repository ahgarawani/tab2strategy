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


def begin(activity, query, protocol="postgres", workbook="Requests", category="Data", pid=1):
    """A begin-protocol.query event, shaped like Tableau Desktop 2026.3 writes it."""
    return json.dumps(
        {
            "ts": "2026-12-08T10:00:00.000",
            "pid": pid,
            "k": "begin-protocol.query",
            "a": {"id": activity, "type": "begin"},
            "v": {
                "is-command": False,
                "protocol-class": protocol,
                "protocol-id": 1,
                "query": query,
                "query-category": category,
            },
            "ctx": {"wb": workbook},
        }
    )


def end(activity, rows, pid=1):
    return json.dumps(
        {
            "ts": "2026-12-08T10:00:01.000",
            "pid": pid,
            "k": "end-protocol.query",
            "a": {"id": activity, "type": "end"},
            "v": {"query-trunc": "SELECT", "rows": rows, "protocol-class": "postgres"},
        }
    )


HYPER = 'SELECT "Extract"."Region" AS "Region", SUM(1) AS "usr:Calculation_1:ok" FROM "Extract"."Extract" "Extract" GROUP BY 1'


class QueryLogTests(TestCase):
    def test_pairs_each_query_with_its_logged_rows_and_skips_housekeeping(self):
        lines = [
            json.dumps(
                {
                    "pid": 1,
                    "k": "construct-protocol",
                    "v": {
                        "id": 1,
                        "attributes": {
                            "class": "hyper",
                            "dbname": "C:/Users/x/AppData/Local/Temp/TableauTemp/123/Data/Data/Sales.hyper",
                        },
                    },
                }
            ),
            begin("a1", QUERY),
            begin("a2", QUERY.replace("COUNT(1)", "COUNT(*)")),
            end("a2", 7),
            end("a1", 12),
            begin("a3", "SELECT 1 FROM pg_catalog.pg_class", category="Metadata"),
            begin("a4", 'SELECT * FROM "other"."table"'),
            begin(
                "a5",
                "-- statement does not return rows\nSELECT * INTO TEMPORARY TABLE x",
                category="TempTable",
            ),
            begin("a6", HYPER, protocol="hyper", workbook="Sales"),
            end("a6", 4),
            begin("a7", HYPER, protocol="hyper", workbook="Another workbook"),
            end("a7", 9),
            "not json",
            json.dumps(["a list"]),
        ]
        found = query_log.queries(
            lines, tables=["migration_contract.nyc311_100"], workbook=["sales"]
        )
        self.assertEqual(
            [(f["protocol"], f["logged_rows"]) for f in found],
            [("postgres", 12), ("postgres", 7), ("hyper", 4)],
        )
        self.assertEqual(found[0]["sql"], QUERY)
        self.assertEqual(found[2]["extract"], "Data/Data/Sales.hyper")

    def test_only_single_read_only_statements_are_replayed(self):
        self.assertTrue(query_log.safe(QUERY))
        self.assertTrue(query_log.safe("WITH x AS (SELECT 1) SELECT * FROM x;"))
        self.assertTrue(query_log.safe('SELECT "Set" AS "Insert", \'drop\' FROM t'))
        for query in (
            "SELECT 1; DROP TABLE x",
            "DELETE FROM x",
            "SELECT pg_sleep(10)",
            "WITH d AS (DELETE FROM x RETURNING *) SELECT * FROM d",
            "SELECT set_config('a', 'b', false)",
            "SELECT * INTO TEMPORARY TABLE t FROM x",
        ):
            with self.subTest(query):
                self.assertFalse(query_log.safe(query))

    def test_replay_compares_with_the_logged_row_count(self):
        items = [
            {"sql": QUERY, "protocol": "postgres", "logged_rows": 2},
            {"sql": QUERY, "protocol": "postgres", "logged_rows": 3},
            {"sql": QUERY, "protocol": "postgres", "logged_rows": None},
            {"sql": "DROP TABLE x", "protocol": "postgres", "logged_rows": 1},
            {"sql": HYPER, "protocol": "hyper", "logged_rows": 2},
        ]
        readings = query_log.replay(
            {"postgres": lambda item, limit: (["agency", "n"], [("A", 1), ("B", None)], 2)},
            items,
        )
        self.assertEqual([r["matches_log"] for r in readings], [True, False, None, None, None])
        self.assertEqual(readings[0]["rows"], [["A", "1"], ["B", None]])
        self.assertIn("skipped", readings[3])
        self.assertIn("no hyper source", readings[4]["skipped"])

    def test_result_columns_name_their_workbook_fields(self):
        self.assertEqual(query_log.field_of("usr:Calculation_1:ok"), "Calculation_1")
        self.assertEqual(query_log.field_of("sum:days_to_complete:ok"), "days_to_complete")
        self.assertEqual(query_log.field_of("TEMP(downtime)(3558396858)(0)"), "downtime")
        self.assertEqual(query_log.field_of("Region"), "Region")

    def test_an_extract_query_runs_on_the_extract_with_tableaus_engine(self):
        from tableauhyperapi import Connection, CreateMode, HyperProcess, Telemetry
        from tempfile import TemporaryDirectory

        with (
            TemporaryDirectory() as folder,
            HyperProcess(
                Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU, parameters={"log_dir": folder}
            ) as hyper,
        ):
            path = str(Path(folder) / "Sales.hyper")
            with Connection(hyper.endpoint, path, CreateMode.CREATE_AND_REPLACE) as conn:
                conn.execute_command('CREATE SCHEMA "Extract"')
                conn.execute_command('CREATE TABLE "Extract"."Extract" ("Region" TEXT)')
                conn.execute_command(
                    "INSERT INTO \"Extract\".\"Extract\" VALUES ('East'), ('east'), ('West')"
                )
            with Connection(hyper.endpoint, path) as conn:
                run = query_log.hyper_runner(lambda member: conn, ["Data/Sales.hyper"])
                query = (
                    'SELECT "Extract"."Region" AS "Region" FROM "Extract"."Extract" "Extract" '
                    'WHERE (UPPER_FULL("Extract"."Region") COLLATE "binary" = \'EAST\') '
                    "GROUP BY 1"
                )
                columns, rows, total = run({"sql": query, "extract": "Data/Sales.hyper"}, 10)
        self.assertEqual((columns, total), (["Region"], 2))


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
