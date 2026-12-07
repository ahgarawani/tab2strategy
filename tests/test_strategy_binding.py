from pathlib import Path
import tempfile
import unittest
from stc_migration.adapters.strategy.binding import check_binding


class Response:
    status_code = 200

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


class Conn:
    def __init__(self, columns, column_key="columnInfo", count=3):
        self.columns = columns
        self.calls = []
        self.column_key = column_key
        self.count = count

    def get(self, endpoint, params):
        self.calls.append((endpoint, params))
        if endpoint.endswith("/namespaces"):
            return Response({"namespaces": [{"name": "demo", "id": "demo/id"}]})
        if endpoint.endswith("/tables"):
            return Response({"tables": [{"name": "events", "id": "table/id"}]})
        if endpoint.endswith("/result"):
            return Response(
                {
                    "columns": [{"name": c} for c in self.columns],
                    "totalRowCount": self.count,
                    "data": [["example"]],
                }
            )
        return Response({self.column_key: [{"name": c} for c in self.columns]})


class BindingTests(unittest.TestCase):
    def test_refreshed_explicit_binding_and_missing_column(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "source.twb"
            p.write_text("""<workbook><datasources><datasource name="s"><connection class="postgres">
            <relation type="table" table="[demo].[events]"/></connection>
            <column name="[key]" datatype="string"/></datasource></datasources></workbook>""")
            conn = Conn(["key"])
            result = check_binding(conn, p, "A" * 32)
            self.assertTrue(result["passed"])
            self.assertTrue(all(params == {"refresh": "true"} for _, params in conn.calls))
            self.assertIn("demo%2Fid", conn.calls[1][0])
            self.assertFalse(check_binding(Conn([]), p, "A" * 32)["passed"])
            with self.assertRaises(ValueError):
                check_binding(conn, p, "")

    def test_deployed_columns_shape_preview_count_and_unknown_contract(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "source.twb"
            p.write_text("""<workbook><datasources><datasource name="s"><connection class="postgres">
            <relation type="table" table="[demo].[events]"/></connection>
            <column name="[key]" datatype="string"/></datasource></datasources></workbook>""")
            conn = Conn(["key"], column_key="columns")
            result = check_binding(conn, p, "A" * 32, include_preview=True)
            self.assertTrue(result["passed"])
            self.assertEqual(result["strategy_preview"]["total_rows"], 3)
            self.assertEqual(conn.calls[-1][1], {"includeRowCount": "true"})
            self.assertIn("table%2Fid/result", conn.calls[-1][0])
            with self.assertRaises(ValueError):
                check_binding(Conn(["key"], column_key="unknown"), p, "A" * 32)
            with self.assertRaises(ValueError):
                check_binding(Conn(["key"], count=None), p, "A" * 32, include_preview=True)
