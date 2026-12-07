import unittest

from stc_migration.adapters.strategy.mosaic_extension import compile_metric
from stc_migration.domain.visual_ir import instructions


class ExtensionRules(unittest.TestCase):
    def setUp(self):
        self.attributes = {
            "status": {"datatype": "string", "name": "src_status"},
            "unique_key": {"datatype": "string", "name": "src_unique_key"},
        }

    def test_cached_repeat_records_preserves_distinct_and_nonnull_rules(self):
        expression, dtype, rule = compile_metric(
            "COUNT([unique_key]) - COUNTD([unique_key])", self.attributes
        )
        self.assertIn("Count<Distinct=False>([src_unique_key]@ID)", expression)
        self.assertIn("Count<Distinct=True>([src_unique_key]@ID)", expression)
        self.assertEqual(dtype["type"], "int64")
        self.assertEqual(rule, "repeat_records")
        with self.assertRaises(ValueError):
            compile_metric("COUNT([unique_key]) - COUNTD([status])", self.attributes)

    def test_condition_requires_physical_text_binding(self):
        expression, dtype, _ = compile_metric(
            "AVG(IF [status] = 'Closed' THEN 1 ELSE 0 END)", self.attributes
        )
        self.assertEqual(expression, 'Avg(Case([src_status]@ID = "Closed", 1, 0))')
        self.assertEqual(dtype["type"], "numeric")
        with self.assertRaises(ValueError):
            compile_metric(
                "AVG(IF [calculated_status] = 'Closed' THEN 1 ELSE 0 END)", self.attributes
            )
        with self.assertRaises(ValueError):
            compile_metric("SUM(IF [status] = 'Closed' THEN 1 ELSE 0 END)", self.attributes)

    def test_mixed_program_removes_other_metrics_before_gallery_conversion(self):
        plan = {
            "revision": "visual-mixed-v1",
            "metrics": [{"name": "Requests", "source_id": "a"}, {"name": "Rate", "source_id": "b"}],
            "charts": [
                {
                    "visualization": "pie",
                    "title": "Volume",
                    "metric_source_id": "a",
                    "metric_name": "Requests",
                },
                {
                    "visualization": "grid",
                    "title": "Rate",
                    "metric_source_id": "b",
                    "metric_name": "Rate",
                },
            ],
        }
        program = instructions(plan)
        self.assertEqual(
            [operation["expected_role"] for operation in program], ["Pie Chart", "Grid"]
        )
        self.assertEqual(program[0]["remove_metrics"], ["Rate"])
        with self.assertRaises(ValueError):
            instructions({**plan, "revision": "visual-bars-v2"})
