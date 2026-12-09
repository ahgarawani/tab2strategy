"""Layout-route recipes found by migrating the Store Supply Chain accelerator."""

from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

from stc_migration.adapters.strategy.onboarded_metrics import implicit_metric_id
from stc_migration.adapters.tableau.workbook_xml import TABLEAU_USER, parse_workbook
from stc_migration.adapters.translation.zoned_dashboard import compile_zones
from stc_migration.domain.workbook import normalize

WORKBOOK = """
<workbook>
  <datasources><datasource name="ds">
    <connection class="postgres"><relation type="table" table="[demo].[events]"/></connection>
    <column name="[region]" datatype="string" role="dimension"/>
    <column name="[kind]" datatype="string" role="dimension"/>
    <column name="[day]" datatype="date" role="dimension"/>
    <column name="[qty]" datatype="integer" role="measure"/>
    <column name="[Region copy]" caption="Customer" datatype="string" role="dimension">
      <calculation formula="[region]"/>
    </column>
    <column name="[Is Last]" datatype="boolean" role="dimension">
      <calculation formula="LAST()=0"/>
    </column>
    <column name="[Rate]" datatype="real" role="measure">
      <calculation formula="SUM([qty])/COUNT([qty])"/>
    </column>
  </datasource></datasources>
  <worksheets/>
  <dashboards><dashboard name="Overview">
    <size minwidth="1000" maxwidth="1000" minheight="600" maxheight="600"/>
    <zones><zone type-v2="layout-basic" x="0" y="0" w="100000" h="100000">
      <zone type-v2="layout-flow" x="0" y="0" w="100000" h="100000"/>
    </zone></zones>
  </dashboard></dashboards>
  <actions><action caption="Filter1" name="[Action1]">
    <activation auto-clear="true" type="on-select"/>
    <source dashboard="Overview" type="sheet"/>
    <command command="tsc:tsl-filter">
      <param name="special-fields" value="all"/>
      <param name="target" value="Overview"/>
    </command>
  </action></actions>
</workbook>
"""

SHEETS = {
    # name: (mark, rows, cols, encodings, kept kind members)
    "Total": ("Automatic", None, None, [("text", "[ds].[sum:qty:qk]")], None),
    "Trend": (
        "Bar",
        "[ds].[sum:qty:qk]",
        "[ds].[tmn:day:qk]",
        [("color", "[ds].[usr:Is Last:nk]")],
        None,
    ),
    "By Customer": (
        "Automatic",
        "[ds].[none:Region copy:nk]",
        "[ds].[usr:Rate:qk]",
        [("color", "[ds].[usr:Rate:qk]"), ("text", "[ds].[usr:Rate:qk]")],
        "A",
    ),
}


def workbook(path, *, extra_zone=None):
    root = ET.fromstring(WORKBOOK)
    container = root.find(".//zones/zone")
    for index, (name, (mark, rows, cols, encodings, kept)) in enumerate(SHEETS.items()):
        sheet = ET.SubElement(root.find("worksheets"), "worksheet", name=name)
        table = ET.SubElement(sheet, "table")
        ET.SubElement(table, "rows").text = rows
        ET.SubElement(table, "cols").text = cols
        pane = ET.SubElement(ET.SubElement(table, "panes"), "pane")
        ET.SubElement(pane, "mark", {"class": mark})
        channels = ET.SubElement(pane, "encodings")
        for channel, column in encodings:
            ET.SubElement(channels, channel, column=column)
        # The cleared trace Tableau leaves on every sheet a dashboard-wide action targets.
        trace = ET.SubElement(
            table, "filter", {"class": "categorical", "column": "[ds].[Action (Customer)]"}
        )
        ET.SubElement(
            trace,
            "groupfilter",
            {
                "function": "level-members",
                "level": "[Region copy]",
                TABLEAU_USER + "ui-action-filter": "[Action1]",
                TABLEAU_USER + "ui-enumeration": "all",
                TABLEAU_USER + "ui-marker": "enumerate",
            },
        )
        if kept:
            keep = ET.SubElement(
                table, "filter", {"class": "categorical", "column": "[ds].[none:kind:nk]"}
            )
            ET.SubElement(
                keep,
                "groupfilter",
                {
                    "function": "member",
                    "level": "[none:kind:nk]",
                    "member": f'"{kept}"',
                    TABLEAU_USER + "ui-domain": "relevant",
                    TABLEAU_USER + "ui-enumeration": "inclusive",
                    TABLEAU_USER + "ui-marker": "enumerate",
                },
            )
        ET.SubElement(
            container, "zone", name=name, x=str(index * 33000), y="0", w="33000", h="80000"
        )
    ET.SubElement(
        container, "zone", {"type-v2": "empty", "x": "0", "y": "80000", "w": "50000", "h": "20000"}
    )
    if extra_zone is not None:
        ET.SubElement(container, "zone", extra_zone)
    ET.ElementTree(root).write(path)


def model_for(path):
    ir = asdict(normalize(parse_workbook(path)))
    fields = {field["source_name"]: field["id"] for field in ir["fields"]}
    attributes = [
        {
            "id": letter * 32,
            "source_id": fields[f"[{column}]"],
            "datatype": datatype,
            "column": column,
            "name": column,
        }
        for letter, column, datatype in (
            ("C", "region", "string"),
            ("E", "kind", "string"),
            ("F", "day", "date"),
        )
    ]
    return {
        "published": True,
        "reconciliation_passed": True,
        "source_sha256": ir["source_sha256"],
        "model_id": "B" * 32,
        "attributes": attributes,
        "metrics": [
            {"id": "D" * 32, "source_id": fields["[Rate]"], "name": "Rate"},
            {
                "id": "G" * 32,
                "source_id": implicit_metric_id(fields["[qty]"], "sum"),
                "name": "SUM(qty)",
            },
        ],
    }


class StoreRecipeTests(unittest.TestCase):
    def compile(self, **options):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "case.twb"
            workbook(path, extra_zone=options.pop("extra_zone", None))
            return compile_zones(path, model_for(path), "Overview", "A" * 32, **options)

    def test_charts_from_store_shaped_sheets(self):
        charts = {c["source_worksheet"]: c for c in self.compile()["charts"]}
        total, trend, customer = charts["Total"], charts["Trend"], charts["By Customer"]
        # Tableau's own SUM of a column becomes the model's implicit metric.
        self.assertEqual(
            (total["visualization"], total["grain"], total["metric_id"]), ("kpi", "total", "G" * 32)
        )
        # Month bars; the last-mark highlight is recorded, not drawn.
        self.assertEqual((trend["visualization"], trend["grain"]), ("vertical_bar", "month"))
        self.assertEqual(
            trend["differences"],
            ["The latest mark is not highlighted (a Tableau table calculation)."],
        )
        # Customer = [region] stands for region; kept members become a chart filter.
        self.assertEqual(customer["visualization"], "horizontal_bar")
        self.assertEqual(customer["attribute"]["column"], "region")
        self.assertTrue(customer["labels"] and customer["color_by_value"])
        self.assertEqual(
            [(f["attribute"]["column"], f["members"]) for f in customer["fixed_filters"]],
            [("kind", ["A"])],
        )

    def test_dashboard_wide_action_makes_every_chart_filter_the_others(self):
        filters = {f["source_worksheet"]: f["targets"] for f in self.compile()["filters"]}
        # A KPI has no members to select, so it filters nothing.
        self.assertEqual(
            filters, {"Trend": ["Total", "By Customer"], "By Customer": ["Total", "Trend"]}
        )

    def test_partial_plan_lists_what_it_leaves_out(self):
        image = {"type-v2": "bitmap", "x": "50000", "y": "80000", "w": "50000", "h": "20000"}
        with self.assertRaisesRegex(ValueError, "Unsupported Tableau dashboard zone: bitmap"):
            self.compile(extra_zone=image)
        plan = self.compile(extra_zone=image, partial=True)
        self.assertTrue(plan["partial"])
        self.assertEqual([o["name"] for o in plan["omitted"]], ["Image"])
        self.assertEqual(len(plan["charts"]), 3)


if __name__ == "__main__":
    unittest.main()
