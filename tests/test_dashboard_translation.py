import os
from pathlib import Path
import unittest
from decimal import Decimal
from stc_migration.adapters.translation.dashboard_translation import (
    compile_dashboard_metric,
    plan_dashboard,
)


def source_ir():
    def field(id, name, datatype="datetime", formula=None):
        return {
            "id": id,
            "source_name": "[" + name + "]",
            "caption": name,
            "datatype": datatype,
            "datasource_id": "ds",
            "formula": formula,
            "unresolved_references": [],
        }

    return {
        "fields": [
            field("a", "start"),
            field("b", "end"),
            field(
                "row",
                "Duration",
                "real",
                "IF [end] >= [start] THEN DATEDIFF('minute', [start], [end]) / 60.0 END",
            ),
            field("avg", "Average Duration", "real", "AVG([Duration])"),
        ]
    }


class TranslationTests(unittest.TestCase):
    def test_tableau_action_filter_reads_only_qualified_saved_states(self):
        from xml.etree import ElementTree as ET

        from stc_migration.adapters.tableau.workbook_xml import TABLEAU_USER, saved_action_filter

        node = ET.fromstring(
            '<filter xmlns:user="http://www.tableausoftware.com/xml/user" '
            'class="categorical" column="[ds].[Action (region)]">'
            '<groupfilter function="level-members" level="[region]" '
            'user:ui-action-filter="[Action_1]" user:ui-enumeration="all" '
            'user:ui-marker="enumerate"/></filter>'
        )
        self.assertEqual(saved_action_filter(node), ("[Action_1]", "ds", "region", None))
        group = node[0]
        group.set("function", "member")
        group.set("member", '"Central"')
        self.assertIsNone(saved_action_filter(node))
        group.set(TABLEAU_USER + "ui-enumeration", "inclusive")
        group.set(TABLEAU_USER + "ui-domain", "database")
        self.assertEqual(saved_action_filter(node), ("[Action_1]", "ds", "region", "Central"))
        group.set("member", "NULL")
        self.assertIsNone(saved_action_filter(node))

    def test_zoned_saved_member_requires_agreement_across_targets(self):
        from dataclasses import asdict
        from tempfile import TemporaryDirectory
        from xml.etree import ElementTree as ET

        from stc_migration.adapters.tableau.workbook_xml import TABLEAU_USER, parse_workbook
        from stc_migration.adapters.translation.zoned_dashboard import compile_zones
        from stc_migration.domain.workbook import normalize

        root = ET.fromstring("""
            <workbook>
              <datasources><datasource name="ds">
                <connection class="postgres"><relation type="table" table="[demo].[events]"/></connection>
                <column name="[region]" datatype="string" role="dimension"/>
                <column name="[Count]" datatype="integer" role="measure"><calculation formula="COUNT([region])"/></column>
              </datasource></datasources>
              <worksheets/>
              <dashboards><dashboard name="Overview">
                <size minwidth="600" maxwidth="600" minheight="200" maxheight="200"/>
                <zones><zone/></zones>
              </dashboard></dashboards>
              <actions><action name="[Action_1]">
                <activation auto-clear="true" type="on-select"/>
                <source dashboard="Overview" worksheet="Controller"/>
                <command command="tsc:tsl-filter">
                  <param name="exclude" value="Controller"/>
                  <param name="special-fields" value="all"/>
                  <param name="target" value="Overview"/>
                </command>
              </action></actions>
            </workbook>
        """)
        saved = []
        for index, name in enumerate(("Controller", "Target A", "Target B")):
            sheet = ET.SubElement(root.find("worksheets"), "worksheet", name=name)
            table = ET.SubElement(sheet, "table")
            ET.SubElement(table, "rows").text = "[ds].[none:region:nk]"
            ET.SubElement(table, "cols").text = "[ds].[usr:Count:qk]"
            pane = ET.SubElement(ET.SubElement(table, "panes"), "pane")
            ET.SubElement(pane, "mark", {"class": "Bar"})
            ET.SubElement(
                root.find(".//zones/zone"),
                "zone",
                name=name,
                x=str(index * 33000),
                y="0",
                w="33000",
                h="100000",
            )
            if index:
                f = ET.SubElement(
                    table, "filter", {"class": "categorical", "column": "[ds].[Action (region)]"}
                )
                saved.append(
                    ET.SubElement(
                        f,
                        "groupfilter",
                        {
                            "function": "member",
                            "member": '"Central"',
                            "level": "[region]",
                            TABLEAU_USER + "ui-action-filter": "[Action_1]",
                            TABLEAU_USER + "ui-domain": "database",
                            TABLEAU_USER + "ui-enumeration": "inclusive",
                            TABLEAU_USER + "ui-marker": "enumerate",
                        },
                    )
                )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "case.twb"

            def compile_plan():
                ET.ElementTree(root).write(path)
                ir = asdict(normalize(parse_workbook(path)))
                fields = {field["source_name"]: field["id"] for field in ir["fields"]}
                model = {
                    "published": True,
                    "reconciliation_passed": True,
                    "source_sha256": ir["source_sha256"],
                    "model_id": "B" * 32,
                    "attributes": [
                        {"id": "C" * 32, "source_id": fields["[region]"], "datatype": "string"}
                    ],
                    "metrics": [{"id": "D" * 32, "source_id": fields["[Count]"], "name": "Count"}],
                }
                return compile_zones(path, model, "Overview", "A" * 32)

            self.assertEqual(
                compile_plan()["filters"],
                [
                    {
                        "source_worksheet": "Controller",
                        "targets": ["Target A", "Target B"],
                        "clear": "show_all",
                        "initial_member": "Central",
                    }
                ],
            )
            saved[-1].set("member", '"West"')
            with self.assertRaisesRegex(ValueError, "must agree across all its targets"):
                compile_plan()

    def test_dependency_translation_preserves_guard_and_minute_boundaries(self):
        rule = compile_dashboard_metric(source_ir(), "avg")
        self.assertEqual(rule["row_source_id"], "row")
        self.assertEqual(rule["required_timestamp_columns"], ["start", "end"])
        self.assertEqual(rule["rule"], "avg_guarded_minute_duration_v1")

    def test_hour_boundary_metrics_use_the_workbook_parameter_domain(self):
        ir = source_ir()
        ir["parameters"] = [
            {
                "name": "Response Goal",
                "source_name": "[Goal]",
                "default": "12",
                "datatype": "integer",
                "domain_type": "list",
                "members": [{"value": value} for value in ("6", "12", "18")],
            }
        ]
        field = ir["fields"][3]
        field["formula"] = 'AVG(DATEDIFF("hour", [start], [end]))'
        mean = compile_dashboard_metric(ir, "avg")
        self.assertEqual(mean["rule"], "avg_hour_boundaries_v1")
        self.assertEqual(mean["required_timestamp_columns"], ["start", "end"])
        self.assertIn(
            """DATE_TRUNC('hour', "end") - DATE_TRUNC('hour', "start")""", mean["sql_expression"]
        )

        field["formula"] = (
            'AVG(IF NOT ISNULL([end]) THEN IF DATEDIFF("hour", [start], [end]) '
            "<= [Parameters].[Goal] THEN 1 ELSE 0 END END)"
        )
        opening = compile_dashboard_metric(ir, "avg")
        self.assertEqual(opening["parameter"]["selected"], 12)
        self.assertIn('CASE WHEN "end" IS NOT NULL', opening["sql_expression"])
        alternate = compile_dashboard_metric(ir, "avg", parameter_values={"[Goal]": 18})
        self.assertIn("<= 18 THEN 1.0 ELSE 0.0 END END", alternate["sql_expression"])
        with self.assertRaisesRegex(ValueError, "outside the Tableau parameter domain"):
            compile_dashboard_metric(ir, "avg", parameter_values={"[Goal]": 10})
        field["formula"] = field["formula"].replace("ISNULL([end])", "ISNULL([start])")
        with self.assertRaisesRegex(ValueError, "guard must use the end timestamp"):
            compile_dashboard_metric(ir, "avg")

    def test_unrecognized_dependency_semantics_fail_closed(self):
        for formula in [
            "IF [end] >= [start] THEN DATEDIFF('second', [start], [end]) / 60.0 END",
            "IF [start] >= [end] THEN DATEDIFF('minute', [start], [end]) / 60.0 END",
            "DATEDIFF('minute', [start], [end]) / 60.0",
            "IF [end] >= [start] THEN DATEDIFF('minute', [end], [start]) / 60.0 END",
        ]:
            ir = source_ir()
            ir["fields"][2]["formula"] = formula
            with self.subTest(formula=formula), self.assertRaises(ValueError):
                compile_dashboard_metric(ir, "avg")
        ir = source_ir()
        ir["fields"][0]["formula"] = "NOW()"
        with self.assertRaises(ValueError):
            compile_dashboard_metric(ir, "avg")

    @unittest.skipUnless(
        os.environ.get("RUN_POSTGRES_CONTRACT") == "1",
        "Explicit local PostgreSQL contract run required",
    )
    def test_sql_boundary_and_null_semantics_against_postgres(self):
        import psycopg
        from stc_migration.adapters.strategy.settings import worker_settings as load_settings

        s = load_settings()
        sql = compile_dashboard_metric(source_ir(), "avg")["sql_expression"]
        cases = [
            ("2024-01-01 23:59:59.9", "2024-01-02 00:00:00.1"),
            ("2024-01-01 12:34:59", "2024-01-01 12:34:59.5"),
            ("2024-01-01 12:34:59", "2024-01-01 12:34:58"),
            (None, "2024-01-01 12:34:59"),
            ("2024-01-01 12:34:59", None),
            ("2024-01-01 12:00:59", "2024-01-01 12:02:29"),
        ]
        values = ",".join(["(%s::timestamp,%s::timestamp)"] * len(cases))
        query = "SELECT " + sql + " FROM (VALUES " + values + ') AS cases("start","end")'
        with psycopg.connect(
            host="127.0.0.1",
            port=s.get("PGHOST_PORT", "54329"),
            dbname=s.get("PGDATABASE", "stc_poc"),
            user="poc_migration_ro",
            password=s["POC_READER_PASSWORD"],
        ) as pg:
            with pg.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute(query, [v for row in cases for v in row])
                result = cur.fetchone()[0]
        self.assertLess(abs(result - Decimal(1) / 60), Decimal("1e-16"))

    def test_native_layout_and_metric_plan_comes_from_selected_dashboard(self):
        import tempfile
        import xml.etree.ElementTree as ET
        from stc_migration.adapters.strategy.dashboard import report_body

        root = ET.Element("workbook")
        ds = ET.SubElement(ET.SubElement(root, "datasources"), "datasource", name="ds")
        conn = ET.SubElement(ds, "connection", {"class": "postgres"})
        ET.SubElement(conn, "relation", type="table", table="[demo].[events]")
        for name, dtype in [
            ("agency", "string"),
            ("key", "string"),
            ("start", "datetime"),
            ("end", "datetime"),
        ]:
            ET.SubElement(ds, "column", name="[" + name + "]", datatype=dtype, role="dimension")
        for name, formula in [
            ("Requests", "COUNT([key])"),
            ("Duration", source_ir()["fields"][2]["formula"]),
            ("Average Duration", "AVG([Duration])"),
        ]:
            col = ET.SubElement(
                ds, "column", name="[" + name + "]", caption=name, datatype="real", role="measure"
            )
            ET.SubElement(col, "calculation", formula=formula)
        sheets = ET.SubElement(root, "worksheets")
        for title, measure in [
            ("Requests by Agency", "Requests"),
            ("Duration by Agency", "Average Duration"),
        ]:
            ws = ET.SubElement(sheets, "worksheet", name=title)
            table = ET.SubElement(ws, "table")
            ET.SubElement(table, "rows").text = "[ds].[none:agency:nk]"
            ET.SubElement(table, "cols").text = "[ds].[usr:" + measure + ":qk]"
            ET.SubElement(
                ET.SubElement(ET.SubElement(table, "panes"), "pane"), "mark", {"class": "Bar"}
            )
        dash = ET.SubElement(ET.SubElement(root, "dashboards"), "dashboard", name="Control Tower")
        zones = ET.SubElement(dash, "zones")
        for title, x in [("Requests by Agency", 0), ("Duration by Agency", 50000)]:
            ET.SubElement(zones, "zone", name=title, x=str(x), y="0", w="50000", h="100000")
        # Phone layout duplication must not be mistaken for extra desktop charts.
        device = ET.SubElement(dash, "devicelayouts")
        ET.SubElement(device, "zone", name="Requests by Agency")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.twb"
            ET.ElementTree(root).write(path)
            plan, ir = plan_dashboard(path, "Control Tower", "A" * 32, "B" * 32)
            self.assertEqual(
                [c["source_worksheet"] for c in plan["charts"]],
                ["Requests by Agency", "Duration by Agency"],
            )
            self.assertEqual(len(plan["metrics"]), 2)
            self.assertEqual(plan["charts"][1]["source_zone"]["x"], 50000)
            self.assertIn("AVG(CASE WHEN", plan["source_sql"])
            body = report_body(plan, "C" * 32)
            self.assertEqual(len(body["dataSource"]["table"]["metrics"]), 2)
            self.assertEqual(
                body["dataSource"]["table"]["metrics"][1]["dataType"]["type"], "numeric"
            )
            named, _ = plan_dashboard(
                path, "Control Tower", "A" * 32, "B" * 32, "Another deployment"
            )
            self.assertNotEqual(plan["plan_sha256"], named["plan_sha256"])
            zones[1].set("x", "40000")
            ET.ElementTree(root).write(path)
            with self.assertRaisesRegex(ValueError, "side by side"):
                plan_dashboard(path, "Control Tower", "A" * 32, "B" * 32)
