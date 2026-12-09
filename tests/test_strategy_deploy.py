import tempfile
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

from stc_migration.adapters.strategy.deploy import plan_model, Deployment


def workbook(path):
    root = ET.Element("workbook")
    ds = ET.SubElement(ET.SubElement(root, "datasources"), "datasource", name="source")
    conn = ET.SubElement(ds, "connection", {"class": "postgres"})
    ET.SubElement(conn, "relation", type="table", table="[demo].[events]")
    for name in ["key", "status"]:
        ET.SubElement(ds, "column", name="[" + name + "]", datatype="string", role="dimension")
    for name, formula in [
        ("Requests", "COUNT([key])"),
        ("Closed Rate", 'SUM(IF [status] = "Closed" THEN 1 ELSE 0 END)/COUNT([key])'),
        ("LOD", "{ FIXED [status]: COUNT([key]) }"),
    ]:
        c = ET.SubElement(
            ds, "column", name="[" + name + "]", caption=name, datatype="real", role="measure"
        )
        ET.SubElement(c, "calculation", formula=formula)
    ET.ElementTree(root).write(path)


class Response:
    def __init__(self, code, data=None, headers=None):
        self.status_code, self.data, self.headers = code, data or {}, headers or {}

    def json(self):
        return self.data


class Conn:
    def __init__(self, fail_metric=False):
        self.calls = []
        self.fail_metric = fail_metric

    def post(self, endpoint, **kwargs):
        self.calls.append(("post", endpoint))
        if endpoint.endswith("/metrics") and self.fail_metric:
            return Response(400, {"errors": []})
        if endpoint.endswith("/tables") and endpoint.startswith("/api/model"):
            return Response(
                201,
                {
                    "information": {"objectId": "B" * 32},
                    "physicalTable": {
                        "columns": [
                            {"columnName": name, "information": {"objectId": id * 32}}
                            for name, id in [("key", "C"), ("status", "D")]
                        ]
                    },
                },
            )
        if (
            endpoint.endswith("/attributes")
            or endpoint.endswith("/metrics")
            or endpoint == "/api/model/dataModels"
        ):
            return Response(
                201,
                {
                    "information": {"objectId": "E" * 32},
                    "dataType": kwargs.get("json", {}).get("dataType"),
                },
            )
        if endpoint.endswith("/instances"):
            return Response(204, headers={"X-MSTR-DataModelInstanceId": "F" * 32})
        if endpoint.endswith("/publish"):
            return Response(204)
        return Response(201, {"id": "A" * 32})

    def get(self, endpoint, **kwargs):
        return Response(200, {"id": "A" * 32, "rootTable": {"children": []}})

    def delete(self, endpoint, **kwargs):
        self.calls.append(("delete", endpoint))
        return Response(204)


class DeployTests(unittest.TestCase):
    def test_numeric_live_extension_is_explicit_and_naming_is_hash_bound(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.twb"
            workbook(path)
            root = ET.parse(path).getroot()
            ds = root.find("./datasources/datasource")
            ET.SubElement(ds, "column", name="[amount]", datatype="real", role="measure")
            col = ET.SubElement(
                ds, "column", name="[Revenue]", caption="Revenue", datatype="real", role="measure"
            )
            ET.SubElement(col, "calculation", formula="SUM([amount])")
            ET.ElementTree(root).write(path)
            default = plan_model(path, "A" * 32, "B" * 32)
            self.assertNotIn("Revenue", [m["name"] for m in default["metrics"]])
            live = plan_model(path, "A" * 32, "B" * 32, experimental_numeric=True)
            metric = next(m for m in live["metrics"] if m["name"] == "Revenue")
            self.assertEqual(metric["formula"], 'ApplyAgg("SUM(#0)", [src_amount]@ID)')
            overlay = {"schema_version": 1, "target_names": {metric["source_id"]: "Billed Revenue"}}
            named = plan_model(
                path, "A" * 32, "B" * 32, experimental_numeric=True, naming_overrides=overlay
            )
            self.assertIn("Billed Revenue", [m["name"] for m in named["metrics"]])
            self.assertNotEqual(named["plan_sha256"], live["plan_sha256"])
            cached = plan_model(
                path, "A" * 32, "B" * 32, serve_mode="in_memory", experimental_numeric=True
            )
            self.assertNotIn("Revenue", [m["name"] for m in cached["metrics"]])

    def test_source_derived_plan_and_explicit_exceptions(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.twb"
            workbook(path)
            p = plan_model(path, "A" * 32, "B" * 32)
            self.assertEqual(p, plan_model(path, "A" * 32, "B" * 32))
            self.assertEqual(len(p["metrics"]), 2)
            self.assertEqual(p["metrics"][0]["target_data_type"]["type"], "int64")
            self.assertEqual(p["metrics"][1]["target_data_type"]["type"], "numeric")
            self.assertIn('ApplyAgg("COUNT(#0)", [src_key]@ID)', p["metrics"][0]["formula"])
            self.assertIn("NULLIF(COUNT(#1), 0)", p["metrics"][1]["formula"])
            self.assertEqual(p["exceptions"][0]["status"], "manual_review")
            self.assertNotEqual(
                p["plan_sha256"], plan_model(path, "C" * 32, "B" * 32)["plan_sha256"]
            )

    def test_contract_cleans_up_without_committing_and_failure_is_journaled(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.twb"
            workbook(path)
            p = plan_model(path, "A" * 32, "B" * 32)
            for fail in [False, True]:
                conn = Conn(fail)
                worker = Deployment(conn, p, Path(d) / str(fail))
                if fail:
                    with self.assertRaises(RuntimeError):
                        worker.build()
                else:
                    worker.build()
                self.assertFalse(worker.state["committed"])
                self.assertFalse(any("/commit" in e for _, e in conn.calls))
                self.assertEqual(sum(m == "delete" for m, _ in conn.calls), 2)
                self.assertEqual(worker.state["workspace_cleanup_http"], 204)

    def test_live_model_skips_cache_publication_and_retains_exceptions(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.twb"
            workbook(path)
            p = plan_model(path, "A" * 32, "B" * 32)
            conn = Conn()
            worker = Deployment(conn, p, Path(d) / "run")
            with self.assertRaises(ValueError):
                worker.publish()
            worker.build(commit=True)
            worker.publish()
            self.assertTrue(worker.state["committed"])
            self.assertEqual(worker.state["publication_status"], "not_applicable_connect_live")
            # Nothing to load: a committed live model is ready to query.
            self.assertTrue(worker.state["published"])
            self.assertFalse(any(e.endswith("/publish") for _, e in conn.calls))
            self.assertEqual(len(worker.state["exceptions"]), 1)

    def test_cleanup_failure_does_not_mask_metric_error_or_skip_other_cleanup(self):
        class CleanupConn(Conn):
            def delete(self, endpoint, **kwargs):
                self.calls.append(("delete", endpoint))
                if "/changesets/" in endpoint:
                    raise TimeoutError("cleanup timeout")
                return Response(204)

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.twb"
            workbook(path)
            p = plan_model(path, "A" * 32, "B" * 32)
            conn = CleanupConn(fail_metric=True)
            worker = Deployment(conn, p, Path(d) / "run")
            with self.assertRaisesRegex(RuntimeError, "HTTP 400"):
                worker.build()
            self.assertFalse(worker.state["cleanup_complete"])
            self.assertEqual(worker.state["workspace_cleanup_http"], 204)
            self.assertEqual(worker.state["error_type"], "RuntimeError")

    def test_cached_publication_waits_for_completion_before_cleanup(self):
        class PublishConn(Conn):
            def __init__(self):
                super().__init__()
                self.polls = 0

            def get(self, endpoint, **kwargs):
                self.calls.append(("get", endpoint))
                self.polls += 1
                self.assert_header = kwargs["headers"]["X-MSTR-DataModelInstanceId"]
                return Response(
                    200,
                    {
                        "status": 6 if self.polls == 1 else 1,
                        "tables": [{"status": "publishing" if self.polls == 1 else "completed"}],
                    },
                )

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.twb"
            workbook(path)
            p = plan_model(path, "A" * 32, "B" * 32, "in_memory")
            self.assertNotEqual(
                p["plan_sha256"], plan_model(path, "A" * 32, "B" * 32)["plan_sha256"]
            )
            c = PublishConn()
            w = Deployment(c, p, Path(d) / "out")
            w.state.update(committed=True, model_id="A" * 32, table_id="B" * 32)
            w.publish(poll_interval=0)
            self.assertTrue(w.state["published"])
            self.assertEqual(c.polls, 2)
            self.assertEqual(c.assert_header, "F" * 32)
            self.assertEqual(
                c.calls[-1], ("delete", "/api/dataModels/" + "A" * 32 + "/instances/" + "F" * 32)
            )
            count = len(c.calls)
            w.publish()
            self.assertEqual(len(c.calls), count)

    def test_cached_publication_surfaces_table_error_and_cleans_up(self):
        class ErrorConn(Conn):
            def get(self, endpoint, **kwargs):
                return Response(
                    200, {"status": 1, "tables": [{"status": "error", "errorMessage": "failure"}]}
                )

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.twb"
            workbook(path)
            p = plan_model(path, "A" * 32, "B" * 32, "in_memory")
            w = Deployment(ErrorConn(), p, Path(d) / "out")
            w.state.update(committed=True, model_id="A" * 32, table_id="B" * 32)
            with self.assertRaisesRegex(RuntimeError, "publication failed"):
                w.publish()
            self.assertFalse(w.state["published"])
            self.assertEqual(w.state["publication_status"], "failed")
            self.assertEqual(w.state["publication_instance_cleanup_http"], 204)

    def test_plan_revision_guard_preserves_existing_target_journal(self):
        import json
        from stc_migration.adapters.strategy.deploy import guard_existing_plan

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "deployment.json"
            state = {
                "plan_sha256": "old",
                "model_id": "A" * 32,
                "steps": [{"status": "outcome_unknown"}],
            }
            path.write_text(json.dumps(state))
            before = path.read_bytes()
            guard_existing_plan(d, {"plan_sha256": "old"})
            with self.assertRaisesRegex(ValueError, "new output directory"):
                guard_existing_plan(d, {"plan_sha256": "new"})
            self.assertEqual(path.read_bytes(), before)

    def test_cached_plan_uses_zero_safe_nondistinct_count_and_blocks_ratio(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "source.twb"
            workbook(path)
            plan = plan_model(path, "A" * 32, "B" * 32, "in_memory")
            self.assertEqual(plan["adapter_revision"], "mosaic-in-memory-count-v1")
            self.assertEqual(len(plan["metrics"]), 1)
            self.assertEqual(
                plan["metrics"][0]["formula"], "NullToZero(Count<Distinct=False>([src_key]@ID))"
            )
            self.assertFalse(any("ApplyAgg" in m["formula"] for m in plan["metrics"]))
            self.assertTrue(
                any(
                    e["caption"] == "Closed Rate" and e["status"] == "target_manual_review"
                    for e in plan["exceptions"]
                )
            )
