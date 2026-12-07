"""Exercise the two reconciliation use cases without external connections."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from stc_migration.application.reconcile_dashboard import reconcile_dashboard
from stc_migration.application.reconcile_mosaic import reconcile_mosaic
from stc_migration.adapters.evidence.run_store import read, write


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.profile = self.folder / "profile.json"
        write(
            self.profile,
            {
                "source_table": "mart.requests",
                "group_column": "region",
                "metric_columns": {"Requests": "total"},
                "absolute_tolerances": {"total": "0"},
                "reference_sql_file": "ref.sql",
                "reference_sql_statement_index": 0,
                "filter_context": {},
                "tableau_exports": {
                    "total": {"path": "source.tsv", "header": ["Region", "Requests"]}
                },
            },
        )
        (self.folder / "ref.sql").write_text("SELECT region, total FROM reference;")
        (self.folder / "source.tsv").write_text("Region\tRequests\nA\t2\n")
        self.plan = {
            "namespace": "mart",
            "table": "requests",
            "source_sha256": "source",
            "plan_sha256": "plan",
            "report_source": {"namespace": "mart", "table": "requests"},
            "attribute": {"column": "region"},
        }
        write(self.folder / "plan.json", self.plan)
        write(self.folder / "dashboard_plan.json", self.plan)
        self.query_warehouse = Mock(return_value=[{"region": "A", "total": 2}])

    def frame(self, count):
        try:
            from pandas import DataFrame
        except ImportError:
            self.skipTest("DataFrame dependency for live query results")
        return DataFrame([{"region": "A", "Requests": count}])

    def test_model_records_sql_and_tableau_evidence(self):
        write(
            self.folder / "deployment.json",
            {"model_id": "model", "metrics": [{"name": "Requests"}]},
        )
        fetch = Mock(return_value=self.frame(2))
        report = reconcile_mosaic(
            self.folder,
            self.profile,
            root_dir=self.folder,
            open_ports=lambda: (fetch, self.query_warehouse),
        )
        self.assertTrue(report["sql"]["total"]["passed"])
        self.assertTrue(report["tableau"]["total"]["passed"])
        self.assertEqual(
            report, read(self.folder / "validation/region/reconciliation.json")
        )
        self.assertEqual(
            read(self.folder / "deployment.json")["metrics"][0]["status"],
            "executed_and_reconciled",
        )
        self.query_warehouse.assert_called_once_with(
            "SELECT region, total FROM reference"
        )

    def test_dashboard_checkpoints_before_conditional_publication(self):
        for count, passed in ((2, True), (3, False)):
            with self.subTest(count=count):
                worker = Mock()
                worker.state = {
                    "dashboard_id": "dashboard",
                    "report_metrics": [{"name": "Requests"}],
                    "binding_scope": "mosaic",
                    "chart_mappings": [{"chart": "bar"}],
                }
                strategy = Mock()
                strategy.query_dashboard.return_value = self.frame(count), worker
                strategy.publish.side_effect = (
                    lambda w: w.checkpoint.assert_called_once_with()
                )
                report = reconcile_dashboard(
                    self.folder,
                    self.profile,
                    root_dir=self.folder,
                    charts=True,
                    publish_to_own_library=True,
                    open_ports=lambda: (strategy, self.query_warehouse),
                )
                self.assertEqual(report["passed"], passed)
                worker.save.assert_called_once_with(
                    "validation/reconciliation.json", report
                )
                worker.checkpoint.assert_called_once_with()
                self.assertEqual(
                    worker.state["visualization_reconciliation_passed"], passed
                )
                self.assertEqual(strategy.publish.call_count, int(passed))

    def test_source_mismatch_is_rejected_before_opening_ports(self):
        config = read(self.profile)
        config["source_table"] = "another.table"
        write(self.profile, config)
        write(self.folder / "deployment.json", {})
        for reconcile in (reconcile_mosaic, reconcile_dashboard):
            open_ports = Mock()
            with self.subTest(reconcile=reconcile), self.assertRaises(ValueError):
                reconcile(self.folder, self.profile, open_ports=open_ports)
            open_ports.assert_not_called()
