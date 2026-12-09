"""Columns a sheet aggregates without a calculated field become metrics too."""

from types import SimpleNamespace
from unittest import TestCase

from stc_migration.adapters.strategy.onboarded_metrics import (
    implicit_metric_id,
    lower,
    sheet_aggregates,
)


def field(name, caption, formula=None, source="ds"):
    return SimpleNamespace(
        id=f"field:{name}",
        datasource_id=source,
        source_name=f"[{name}]",
        caption=caption,
        formula=formula,
    )


WORKBOOK = SimpleNamespace(
    fields=[
        field("qty", "Qty Ordered"),
        field("planner", "Planner Name"),
        field("ratio", "Fill Rate", formula="SUM([qty])/SUM([qty])"),
        field("qty", "Qty Ordered", source="other"),
    ],
    worksheets=[
        {
            "rows_expression": "[ds].[sum:qty:qk]",
            "columns_expression": "[ds].[tmn:day:qk]",
            "encodings": [],
        },
        {
            "rows_expression": "",
            "columns_expression": "",
            "encodings": [
                {"channel": "text", "column": "[ds].[ctd:planner:qk]"},
                {"channel": "tooltip", "column": "[ds].[sum:qty:qk]"},
                {"channel": "color", "column": "[ds].[usr:ratio:qk]"},
                {"channel": "size", "column": "[other].[sum:qty:qk]"},
            ],
        },
    ],
)


class SheetAggregateTests(TestCase):
    def test_each_aggregated_column_once_from_its_own_datasource(self):
        found = [(f.source_name, d) for f, d in sheet_aggregates(WORKBOOK, "ds")]
        self.assertEqual(found, [("[qty]", "sum"), ("[planner]", "ctd")])

    def test_calculations_are_not_sheet_aggregates(self):
        self.assertNotIn("[ratio]", [f.source_name for f, _ in sheet_aggregates(WORKBOOK, "ds")])

    def test_the_metric_id_keeps_field_and_aggregation(self):
        self.assertEqual(implicit_metric_id("field:qty", "sum"), "field:qty:sum")

    def test_lowered_like_the_written_formula(self):
        attributes = {
            "qty": {"name": "src_qty", "datatype": "real"},
            "planner": {"name": "src_planner", "datatype": "string"},
        }
        self.assertEqual(lower("SUM([qty])", attributes)[0], "Sum([src_qty]@ID)")
        self.assertIn("Count<Distinct=True>", lower("COUNTD([planner])", attributes)[0])
