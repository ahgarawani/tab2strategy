"""Business-semantic and fail-closed contracts for the generalized visual path."""

import copy
import importlib.util
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from stc_migration.adapters.translation.dashboard_translation import plan_visual_dashboard
from stc_migration.domain.visual_ir import instructions
from stc_migration.adapters.warehouse.stress_validation import evaluate


def workbook():
    r = ET.Element("workbook")
    ds = ET.SubElement(ET.SubElement(r, "datasources"), "datasource", name="ds")
    c = ET.SubElement(ds, "connection", {"class": "postgres"})
    ET.SubElement(c, "relation", type="table", table="[demo].[events]")
    for name, typ in [
        ("region", "string"),
        ("key", "integer"),
        ("amount", "real"),
        ("state", "string"),
    ]:
        ET.SubElement(ds, "column", name="[" + name + "]", datatype=typ, role="dimension")
    for name, formula in [
        ("Revenue", "SUM([amount])"),
        ("Events", "COUNT([key])"),
        ("Mean", "AVG([amount])"),
    ]:
        f = ET.SubElement(
            ds, "column", name="[" + name + "]", caption=name, datatype="real", role="measure"
        )
        ET.SubElement(f, "calculation", formula=formula)
    sheets = ET.SubElement(r, "worksheets")
    dash = ET.SubElement(ET.SubElement(r, "dashboards"), "dashboard", name="Review")
    zones = ET.SubElement(dash, "zones")
    for i, metric in enumerate(["Revenue", "Events", "Mean"]):
        ws = ET.SubElement(sheets, "worksheet", name=metric)
        table = ET.SubElement(ws, "table")
        view = ET.SubElement(table, "view")
        filt = ET.SubElement(
            view, "filter", {"class": "categorical", "column": "[ds].[none:state:nk]"}
        )
        ET.SubElement(
            filt, "groupfilter", function="member", level="[none:state:nk]", member='"Closed"'
        )
        ET.SubElement(view, "aggregation", value="true")
        ET.SubElement(
            ET.SubElement(ET.SubElement(table, "panes"), "pane"), "mark", {"class": "Bar"}
        )
        discrete = "[ds].[none:region:nk]"
        measure = "[ds].[usr:" + metric + ":qk]"
        ET.SubElement(table, "rows").text = measure if i == 1 else discrete
        ET.SubElement(table, "cols").text = discrete if i == 1 else measure
        ET.SubElement(zones, "zone", name=metric, x=str(i * 30000), y="0", w="30000", h="100000")
    return r


class StressContracts(unittest.TestCase):
    def plan(self, root):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "candidate.twb"
            ET.ElementTree(root).write(path)
            return plan_visual_dashboard(path, "Review", "A" * 32, "B" * 32)

    def test_three_visuals_preserve_metric_identity_orientation_and_filter(self):
        plan, ir = self.plan(workbook())
        self.assertEqual(
            [c["visualization"] for c in plan["charts"]],
            ["horizontal_bar", "vertical_bar", "horizontal_bar"],
        )
        self.assertEqual(len(plan["ui_instructions"]), 3)
        self.assertEqual(plan["fixed_filters"], [{"column": "state", "value": "Closed"}])
        self.assertIn("WHERE \"state\" = 'Closed'", plan["source_sql"])
        self.assertIn('SUM("amount")', plan["source_sql"])
        self.assertFalse(plan["consumes_mosaic_model"])

    def test_reference_evaluator_observes_null_count_grain_and_filter(self):
        plan, ir = self.plan(workbook())
        rows = [
            {"region": "A", "key": 1, "amount": Decimal("10"), "state": "Closed"},
            {"region": "A", "key": None, "amount": Decimal("20"), "state": "Closed"},
            {"region": "A", "key": 2, "amount": Decimal("999"), "state": "Open"},
            {"region": "B", "key": 3, "amount": Decimal("4"), "state": "Closed"},
        ]
        values = evaluate(ir, plan, rows)
        self.assertEqual(
            values[0],
            {"group_key": "A", "Revenue": Decimal(30), "Events": Decimal(1), "Mean": Decimal(15)},
        )
        self.assertEqual(values[1]["Revenue"], Decimal(4))

    def test_distinct_formulas_do_not_merge_on_caption(self):
        a = workbook()
        b = workbook()
        b.find("./datasources/datasource/column[@name='[Revenue]']/calculation").set(
            "formula", "AVG([amount])"
        )
        pa, _ = self.plan(a)
        pb, _ = self.plan(b)
        self.assertNotEqual(pa["source_sql"], pb["source_sql"])
        self.assertNotEqual(pa["plan_sha256"], pb["plan_sha256"])

    def test_ambiguous_or_unsupported_contexts_fail_before_deployment(self):
        for variant in [
            "filter_scope",
            "exclusion",
            "parameter",
            "pie",
            "lod",
            "table_calc",
            "sort",
            "encoding",
            "actions",
            "mixed_grain",
            "disaggregate",
            "panes",
            "unknown_filter_attribute",
        ]:
            r = workbook()
            sheets = r.findall("./worksheets/worksheet")
            if variant == "filter_scope":
                sheets[1].find(".//groupfilter").set("member", '"Open"')
            elif variant == "exclusion":
                sheets[0].find(".//groupfilter").set("function", "except")
            elif variant == "parameter":
                ET.SubElement(
                    ET.SubElement(r.find("datasources"), "datasource", name="Parameters"),
                    "column",
                    name="[P]",
                )
            elif variant == "pie":
                sheets[0].find(".//mark").set("class", "Pie")
            elif variant == "lod":
                r.find("./datasources/datasource/column[@name='[Revenue]']/calculation").set(
                    "formula", "{ FIXED [region] : SUM([amount]) }"
                )
            elif variant == "table_calc":
                r.find("./datasources/datasource/column[@name='[Revenue]']/calculation").set(
                    "formula", "RUNNING_SUM(SUM([amount]))"
                )
            elif variant == "sort":
                ET.SubElement(sheets[0], "sort")
            elif variant == "encoding":
                ET.SubElement(ET.SubElement(sheets[0], "encodings"), "color")
            elif variant == "actions":
                ET.SubElement(ET.SubElement(r, "actions"), "action")
            elif variant == "mixed_grain":
                sheets[0].find("./table/rows").text = "[ds].[none:state:nk]"
            elif variant == "disaggregate":
                sheets[0].find(".//aggregation").set("value", "false")
            elif variant == "panes":
                ET.SubElement(sheets[0].find("./table/panes"), "pane")
            elif variant == "unknown_filter_attribute":
                sheets[0].find(".//groupfilter").set("negated", "true")
            with self.subTest(variant=variant), self.assertRaises(ValueError):
                self.plan(r)

    def test_filter_literal_is_escaped_without_becoming_sql(self):
        r = workbook()
        import json

        value = "O'Reilly'; DROP TABLE x; --"
        for f in r.findall(".//groupfilter"):
            f.set("member", json.dumps(value))
        plan, _ = self.plan(r)
        self.assertIn("'O''Reilly''; DROP TABLE x; --'", plan["source_sql"])

    def test_visual_program_rejects_duplicate_bindings_and_unknown_types(self):
        p, _ = self.plan(workbook())
        for issue in ["type", "title", "metric"]:
            broken = copy.deepcopy(p)
            if issue == "type":
                broken["charts"][0]["visualization"] = "pie"
            if issue == "title":
                broken["charts"][1]["title"] = broken["charts"][0]["title"]
            if issue == "metric":
                broken["charts"][1]["metric_source_id"] = broken["charts"][0]["metric_source_id"]
            with self.subTest(issue=issue), self.assertRaises(ValueError):
                instructions(broken)


@unittest.skipUnless(
    importlib.util.find_spec("mstrio"), "Optional Strategy SDK required for response fixture tests"
)
class VerticalResponseContracts(unittest.TestCase):
    def fixture(self):
        import json

        return json.loads(
            (Path(__file__).parent / "fixtures/strategy_vertical_bar_response.json").read_text()
        )

    def decode(self, data):
        from stc_migration.adapters.strategy.query import canonical_frame

        attr = data["definition"]["grid"]["columns"][0]
        metric = data["definition"]["grid"]["columns"][1]["elements"][0]
        return canonical_frame(data, attr, [metric], "channel")

    def test_real_persisted_vertical_chart_decodes_every_category(self):
        frame = self.decode(self.fixture())
        self.assertEqual(
            dict(zip(frame["channel"], frame["Invoices"])),
            {"Digital": Decimal(31667), "Partner": Decimal(31667), "Retail": Decimal(31666)},
        )
        self.assertEqual(sum(frame["Invoices"]), Decimal(95000))

    def test_incomplete_or_ambiguous_column_headers_are_rejected(self):
        for case in ["duplicate", "missing", "wrong_metric", "partial", "extra_form"]:
            d = self.fixture()
            if case == "duplicate":
                d["data"]["headers"]["columns"][0] = [0, 0, 2]
            elif case == "missing":
                d["data"]["metricValues"]["raw"][0].pop()
            elif case == "wrong_metric":
                d["data"]["headers"]["columns"][1][0] = 1
            elif case == "partial":
                d["data"]["paging"]["total"] = 2
            elif case == "extra_form":
                d["definition"]["grid"]["columns"][0]["forms"].append({"name": "unrequested"})
            with self.subTest(case=case), self.assertRaises(ValueError):
                self.decode(d)


if __name__ == "__main__":
    unittest.main()
