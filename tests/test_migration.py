"""Compiler contracts use synthetic XML; live Desktop workbooks are checked separately."""

from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from stc_migration.adapters.translation.semantic_compiler import normalize, compile_workbook, run
from stc_migration.adapters.tableau.workbook_xml import parse_workbook

FIXTURE = """<workbook version="test"><datasources><datasource name="source">
<connection class="postgres" dbname="demo"><relation type="table" table="[public_data].[events]"/></connection>
<column name="[key]" datatype="string" role="dimension"/>
<column name="[status]" datatype="string" role="dimension"/>
<column name="[value]" datatype="real" role="measure"/>
<column name="[requests]" caption="Requests" datatype="integer"><calculation formula="COUNT([key])"/></column>
<column name="[duration]" caption="Duration" datatype="real"><calculation formula="DATEDIFF('minute', [key], [key])"/></column>
<column name="[avg_duration]" caption="Average Duration" datatype="real"><calculation formula="AVG([duration])"/></column>
<column name="[ratio]" caption="Closed Rate" datatype="real"><calculation formula='SUM(IF [status] = "Closed" THEN 1 ELSE 0 END) / COUNT([key])'/></column>
</datasource></datasources><worksheets><worksheet name="Example"><table><rows>[source].[key]</rows></table></worksheet></worksheets>
<dashboards><dashboard name="Demo"/></dashboards></workbook>"""


class MigrationTests(unittest.TestCase):
    def workbook(self, folder, xml=FIXTURE):
        path = Path(folder) / "test.twb"
        path.write_text(xml)
        return path, normalize(parse_workbook(path))

    def test_exact_rules_dependencies_and_visual_exceptions(self):
        with tempfile.TemporaryDirectory() as d:
            _, wb = self.workbook(d)
            model, mappings, report = compile_workbook(wb, "PG")
            by_name = {m["caption"]: m for m in mappings}
            self.assertEqual(by_name["Requests"]["status"], "candidate")
            self.assertEqual(by_name["Duration"]["status"], "manual_review")
            self.assertEqual(by_name["Average Duration"]["status"], "blocked_dependency")
            self.assertEqual(by_name["Closed Rate"]["status"], "candidate")
            self.assertEqual(report["calculated_fields"], 4)
            self.assertTrue(all(o["status"] == "unsupported" for o in report["operations"]))
            expressions = [
                m["expression"]["dialects"][0]["expression"]
                for m in model["datasets"][0]["metrics"]
            ]
            self.assertIn('COUNT("key")', expressions)
            self.assertTrue(any("NULLIF" in e and "1.0" in e for e in expressions))

    def test_unresolved_references_and_unmatched_suffix_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            _, wb = self.workbook(
                d, FIXTURE.replace("COUNT([key])", "COUNT([missing]) + UNSUPPORTED()")
            )
            _, mappings, _ = compile_workbook(wb, "PG")
            self.assertTrue(all(m["status"] != "candidate" for m in mappings))

    def test_custom_sql_blocks_candidates(self):
        with tempfile.TemporaryDirectory() as d:
            _, wb = self.workbook(d)
            wb = replace(wb, sources=(replace(wb.sources[0], custom_sql=True),))
            model, mappings, _ = compile_workbook(wb, "PG")
            self.assertIsNone(model)
            self.assertFalse(any(m["status"] == "candidate" for m in mappings))

    def test_deterministic_artifacts_and_no_target_ids(self):
        with tempfile.TemporaryDirectory() as d:
            path, _ = self.workbook(d)
            a, b = Path(d) / "a", Path(d) / "b"
            run(path, a, "PG")
            run(path, b, "PG")
            self.assertEqual(
                {p.name: p.read_bytes() for p in a.iterdir()},
                {p.name: p.read_bytes() for p in b.iterdir()},
            )
            self.assertTrue(
                all(
                    m["target_platform_id"] is None
                    for m in json.loads((a / "object_mappings.json").read_text())
                )
            )
            # No candidate from a failed conversion may survive a rerun.
            path.write_text(FIXTURE.replace('class="postgres"', 'class="unsupported"'))
            run(path, a, "PG")
            self.assertFalse((a / "candidate_ossie.yaml").exists())

    def test_invalid_alias_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            _, wb = self.workbook(d)
            with self.assertRaises(ValueError):
                compile_workbook(wb, "bad; DROP")
