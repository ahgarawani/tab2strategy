import copy
import json
from pathlib import Path
import tempfile
import unittest
from stc_migration.adapters.strategy.dashboard import plan_grid, report_body, GridDeployment


class DashboardTests(unittest.TestCase):
    def test_real_mosaic_subset_binding_rejects_a_different_model(self):
        fixture = json.loads(
            (Path(__file__).parent / "fixtures/strategy_mosaic_subset_binding.json").read_text()
        )
        with tempfile.TemporaryDirectory() as directory:
            worker = GridDeployment(None, fixture["plan"], directory)
            worker.bind_report(fixture["report"])
            self.assertEqual(worker.state["binding_scope"], "mosaic_model")
            changed = copy.deepcopy(fixture["report"])
            changed["dataSource"]["cube"]["objectId"] = "F" * 32
            with self.assertRaisesRegex(ValueError, "planned Mosaic model"):
                worker.bind_report(changed)

    def setUp(self):
        self.ir = {
            "source_sha256": "abc",
            "fields": [
                {"source_name": "[agency]", "datasource_id": "ds", "id": "attr"},
                {"source_name": "[calc]", "datasource_id": "ds", "id": "metric"},
            ],
            "worksheets": [
                {
                    "name": "Agency",
                    "filters": [],
                    "rows_expression": "[ds].[none:agency:nk]",
                    "columns_expression": "[ds].[usr:calc:qk]",
                }
            ],
        }
        self.model = {
            "source_sha256": "abc",
            "committed": True,
            "model_id": "A" * 32,
            "attributes": [
                {"source_id": "attr", "id": "B" * 32, "name": "src_agency", "column": "agency"}
            ],
            "metrics": [{"source_id": "metric", "id": "C" * 32, "name": "Requests"}],
        }

    def test_plan_uses_source_shelves_and_persistent_ids(self):
        plan = plan_grid(self.ir, self.model, "Agency", "D" * 32)
        self.assertEqual(plan, plan_grid(self.ir, self.model, "Agency", "D" * 32))
        body = report_body(plan, "E" * 32)
        self.assertEqual(body["dataSource"]["cube"]["objectId"], self.model["model_id"])
        self.assertEqual(body["grid"]["viewTemplate"]["rows"]["units"][0]["id"], "B" * 32)
        self.assertEqual(
            body["grid"]["viewTemplate"]["columns"]["units"][0]["elements"][0]["id"], "C" * 32
        )
        changed = copy.deepcopy(self.model)
        changed["model_id"] = "F" * 32
        self.assertNotEqual(
            plan["plan_sha256"], plan_grid(self.ir, changed, "Agency", "D" * 32)["plan_sha256"]
        )

    def test_filters_dates_unsupported_metrics_and_hash_drift_fail_closed(self):
        for kind in ["filter", "date", "metric", "hash"]:
            ir, model = copy.deepcopy(self.ir), copy.deepcopy(self.model)
            if kind == "filter":
                ir["worksheets"][0]["filters"] = [{"expression": "test"}]
            if kind == "date":
                ir["worksheets"][0]["rows_expression"] = "[ds].[tmn:agency:qk]"
            if kind == "metric":
                model["metrics"] = []
            if kind == "hash":
                model["source_sha256"] = "changed"
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                plan_grid(ir, model, "Agency", "D" * 32)

    def test_rerun_reuses_saved_objects_and_blocks_uncertain_requests(self):
        plan = plan_grid(self.ir, self.model, "Agency", "D" * 32)

        class NoWrites:
            def post(self, **kwargs):
                raise AssertionError("Saved objects must be reused")

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "dashboard.json"
            state = {
                "plan_sha256": plan["plan_sha256"],
                "steps": [],
                "report_saved": True,
                "report_id": "E" * 32,
                "dashboard_id": "F" * 32,
            }
            path.write_text(json.dumps(state))
            self.assertEqual(GridDeployment(NoWrites(), plan, d).build("D" * 32), state)
            state["steps"] = [{"status": "outcome_unknown"}]
            path.write_text(json.dumps(state))
            with self.assertRaisesRegex(ValueError, "Uncertain"):
                GridDeployment(NoWrites(), plan, d)

    def sql_plan(self):
        from stc_migration.adapters.strategy.dashboard import plan_sql_projection

        ir = copy.deepcopy(self.ir)
        ir["fields"][0]["caption"] = "Agency"
        semantic = {
            "source_sha256": "abc",
            "namespace": "public_data",
            "table": "nyc311",
            "datasource_id": "E1E38443D8494395C69E3FB01EE2711A",
            "attributes": [
                {"column": "agency", "datatype": "string"},
                {"column": "unique_key", "datatype": "string"},
            ],
            "metrics": [{"source_id": "metric", "source_formula": "COUNT([unique_key])"}],
        }
        grid = plan_grid(ir, self.model, "Agency", "D" * 32)
        return plan_sql_projection(grid, semantic, ir), semantic, ir, grid

    def test_sql_fallback_preserves_count_input_and_allocates_report_local_ids(self):
        from stc_migration.adapters.strategy.dashboard import plan_sql_projection

        plan, semantic, ir, grid = self.sql_plan()
        self.assertIn('COUNT("unique_key")', plan["source_sql"])
        self.assertNotIn("COUNT(*)", plan["source_sql"])
        self.assertFalse(plan["consumes_mosaic_model"])
        self.assertNotEqual(plan["plan_sha256"], grid["plan_sha256"])
        self.assertEqual(plan, plan_sql_projection(grid, semantic, ir))
        body = report_body(plan, "E" * 32)
        self.assertEqual(body["sourceType"], "custom_sql_free_form")
        self.assertNotIn("id", body["dataSource"]["table"]["attributes"][0])
        self.assertNotIn("id", body["dataSource"]["table"]["metrics"][0])

    def test_sql_projection_rejects_unsupported_semantics_and_identifiers(self):
        from stc_migration.adapters.strategy.dashboard import plan_sql_projection

        _, semantic, ir, grid = self.sql_plan()
        for kind in ["sum", "calculated_input", "identifier", "hash", "date_group"]:
            changed = copy.deepcopy(semantic)
            if kind == "sum":
                changed["metrics"][0]["source_formula"] = "SUM([unique_key])"
            if kind == "calculated_input":
                changed["metrics"][0]["source_formula"] = "COUNT([missing_calculation])"
            if kind == "identifier":
                changed["table"] = "nyc311; DROP TABLE demo"
            if kind == "hash":
                changed["source_sha256"] = "other"
            if kind == "date_group":
                changed["attributes"][0]["datatype"] = "datetime"
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                plan_sql_projection(grid, changed, ir)

    def test_actual_ffsql_binding_records_local_ids_and_rejects_target_drift(self):
        plan, _, _, _ = self.sql_plan()
        response = json.loads(
            (Path(__file__).parent / "fixtures/strategy_ffsql_report_binding.json").read_text()
        )
        with tempfile.TemporaryDirectory() as d:
            worker = GridDeployment(None, plan, d)
            worker.bind_report(response)
            self.assertEqual(worker.state["binding_scope"], "report_local_sql_projection")
            self.assertNotEqual(worker.state["report_attribute"]["id"], plan["attribute"]["id"])
            for kind in ["sql", "column", "object_id"]:
                changed = copy.deepcopy(response)
                if kind == "sql":
                    changed["dataSource"]["table"]["physicalTable"]["sqlExpression"]["tree"][
                        "children"
                    ][0]["variant"]["value"] = "SELECT 1"
                if kind == "column":
                    changed["dataSource"]["table"]["metrics"][0]["expression"]["tree"]["name"] = (
                        "group_key"
                    )
                if kind == "object_id":
                    changed["grid"]["viewTemplate"]["rows"]["units"][0]["id"] = "E" * 32
                with self.subTest(kind=kind), self.assertRaises(ValueError):
                    worker.bind_report(changed)

    def test_actual_native_grid_response_contains_complete_numeric_counts(self):
        import importlib.util

        if not importlib.util.find_spec("mstrio"):
            self.skipTest("Optional Strategy SDK parser required")
        from stc_migration.adapters.strategy.query import canonical_frame

        response = json.loads(
            (Path(__file__).parent / "fixtures/strategy_dashboard_agency_response.json").read_text()
        )
        attribute = response["definition"]["grid"]["rows"][0]
        metrics = response["definition"]["grid"]["columns"][0]["elements"]
        frame = canonical_frame(response, attribute, metrics, "agency")
        self.assertEqual(len(frame), 17)
        self.assertEqual(sum(int(x) for x in frame["Requests"]), 1000000)
        self.assertEqual(int(frame.loc[frame.agency == "NYPD", "Requests"].iloc[0]), 381388)
        self.assertEqual(frame.attrs["strategy_metric_types"], {"Requests": "Int64"})

    def test_crash_after_successful_create_blocks_duplicate_retry(self):
        plan = plan_grid(self.ir, self.model, "Agency", "D" * 32)
        with tempfile.TemporaryDirectory() as d:
            for endpoint in [
                "/api/model/reports",
                "/api/documents/" + "0" * 32 + "/instances/" + "A" * 32 + "/saveAs",
            ]:
                state = {
                    "plan_sha256": plan["plan_sha256"],
                    "steps": [
                        {
                            "method": "post",
                            "endpoint": endpoint,
                            "http_status": 201,
                            "status": "received",
                        }
                    ],
                }
                (Path(d) / "dashboard.json").write_text(json.dumps(state))
                with (
                    self.subTest(endpoint=endpoint),
                    self.assertRaisesRegex(ValueError, "lacks an adopted ID"),
                ):
                    GridDeployment(None, plan, d)

    def test_explicit_template_bootstrap_requires_exact_draft_report(self):
        from types import SimpleNamespace

        plan = plan_grid(self.ir, self.model, "Agency", "D" * 32)
        seed = {
            "datasets": [],
            "chapters": [{"pages": [{"visualizations": [{"visualizationType": "grid"}]}]}],
        }
        for report_matches in (True, False):
            with (
                self.subTest(report_matches=report_matches),
                tempfile.TemporaryDirectory() as directory,
            ):
                worker = GridDeployment(None, plan, directory)
                worker.state.update(report_saved=True, report_id="E" * 32)
                responses = [
                    seed,
                    {"id": "0" * 32, "mid": "A" * 32},
                    {"datasets": [{"id": "E" * 32 if report_matches else "F" * 32}]},
                    {"id": "C" * 32},
                ]
                requests = []

                def request(method, endpoint, codes, **kwargs):
                    requests.append((method, endpoint, kwargs))
                    payload = responses[len(requests) - 1]
                    return SimpleNamespace(json=lambda: payload)

                worker.request = request
                if report_matches:
                    state = worker.build("D" * 32, template_id="B" * 32)
                    self.assertEqual(state["dashboard_id"], "C" * 32)
                    self.assertEqual(state["dashboard_template_id"], "B" * 32)
                else:
                    with self.assertRaisesRegex(ValueError, "intended report"):
                        worker.build("D" * 32, template_id="B" * 32)
                    self.assertFalse(any(path.endswith("/saveAs") for _, path, _ in requests))
                self.assertEqual(
                    requests[1][2]["json"], {"templateId": "B" * 32, "datasets": [{"id": "E" * 32}]}
                )
