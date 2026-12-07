import copy
import unittest
from stc_migration.adapters.strategy.mosaic_visual import plan_mosaic_visual, reference_source
from stc_migration.adapters.strategy.dashboard import report_body


def contract():
    ir = {
        "source_sha256": "d" * 64,
        "sources": [{"table": "demo.events"}],
        "fields": [
            {
                "source_name": "[category]",
                "id": "field:category",
                "datasource_id": "ds",
                "formula": None,
                "datatype": "string",
                "caption": "Category",
            },
            {
                "source_name": "[Requests]",
                "id": "field:count",
                "datasource_id": "ds",
                "formula": "COUNT([key])",
                "datatype": "integer",
                "caption": "Requests",
            },
        ],
        "worksheets": [
            {
                "name": "Requests by Category",
                "filters": [],
                "mark_types": ["Bar"],
                "sorts": [],
                "encodings": [],
                "rows_expression": "[ds].[none:category:nk]",
                "columns_expression": "[ds].[usr:Requests:qk]",
            }
        ],
        "dashboards": [
            {
                "name": "Requests",
                "desktop_zones": [
                    {
                        "name": "Requests by Category",
                        "x": "0",
                        "y": "0",
                        "w": "100000",
                        "h": "100000",
                        "children": [],
                    }
                ],
            }
        ],
    }
    model = {
        "source_sha256": ir["source_sha256"],
        "model_id": "C" * 32,
        "committed": True,
        "published": True,
        "query_verified": True,
        "reconciliation_passed": True,
        "attributes": [
            {
                "source_id": "field:category",
                "id": "A" * 32,
                "name": "src_category",
                "column": "category",
            }
        ],
        "metrics": [{"source_id": "field:count", "id": "B" * 32, "name": "Requests"}],
    }
    return ir, model


class MosaicVisualTests(unittest.TestCase):
    def test_report_requires_real_model_identity_and_never_embeds_sql(self):
        ir, model = contract()
        p = plan_mosaic_visual(ir, model, "Requests by Category", "Requests", "F" * 32)
        body = report_body(p, "E" * 32)
        self.assertTrue(p["consumes_mosaic_model"])
        self.assertEqual(body["sourceType"], "cube")
        self.assertEqual(body["dataSource"]["cube"]["objectId"], model["model_id"])
        self.assertEqual(
            body["grid"]["viewTemplate"]["columns"]["units"][0]["elements"][0]["id"], "B" * 32
        )
        self.assertNotIn("source_sql", p)
        self.assertEqual(reference_source(ir, p), {"namespace": "demo", "table": "events"})

    def test_missing_acceptance_or_source_revision_blocks_consumer(self):
        ir, model = contract()
        for flag in ("committed", "published", "query_verified", "reconciliation_passed"):
            altered = copy.deepcopy(model)
            altered[flag] = False
            with self.assertRaises(ValueError):
                plan_mosaic_visual(ir, altered, "Requests by Category", "Requests", "F" * 32)
        model["source_sha256"] = "e" * 64
        with self.assertRaises(ValueError):
            plan_mosaic_visual(ir, model, "Requests by Category", "Requests", "F" * 32)

    def test_visual_ambiguity_and_stale_reference_are_rejected(self):
        ir, model = contract()
        p = plan_mosaic_visual(ir, model, "Requests by Category", "Requests", "F" * 32)
        changed = copy.deepcopy(ir)
        changed["source_sha256"] = "e" * 64
        with self.assertRaises(ValueError):
            reference_source(changed, p)
        changed = copy.deepcopy(ir)
        changed["dashboards"][0]["desktop_zones"].append({"name": "Another sheet"})
        with self.assertRaises(ValueError):
            plan_mosaic_visual(changed, model, "Requests by Category", "Requests", "F" * 32)
        changed = copy.deepcopy(ir)
        changed["worksheets"][0]["mark_types"] = ["Pie"]
        with self.assertRaises(ValueError):
            plan_mosaic_visual(changed, model, "Requests by Category", "Requests", "F" * 32)

    def test_explicit_worksheet_qualification_retains_source_zone_and_scope(self):
        ir, model = contract()
        zones = ir["dashboards"][0]["desktop_zones"]
        zones[0].update(x="25000", w="75000")
        zones.append({"name": "Other worksheet"})
        plan = plan_mosaic_visual(
            ir, model, "Requests by Category", "Requests", "F" * 32, worksheet_only=True
        )
        self.assertEqual(plan["qualification_scope"], "worksheet_only")
        self.assertEqual(plan["source_dashboard"], "Requests")
        self.assertEqual(plan["charts"][0]["source_zone"]["x"], "25000")
