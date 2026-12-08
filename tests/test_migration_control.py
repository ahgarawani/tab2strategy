import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
from stc_migration.adapters.evidence.inventory import Control


def source(path, formula="COUNT([key])", caption="Revenue"):
    r = ET.Element("workbook")
    ds = ET.SubElement(ET.SubElement(r, "datasources"), "datasource", name="ds")
    conn = ET.SubElement(ds, "connection", {"class": "postgres"})
    ET.SubElement(conn, "relation", type="table", table="[demo].[events]")
    for name, typ in [("key", "string"), ("group", "string")]:
        ET.SubElement(ds, "column", name="[" + name + "]", datatype=typ, role="dimension")
    col = ET.SubElement(
        ds, "column", name="[calc]", caption=caption, datatype="real", role="measure"
    )
    ET.SubElement(col, "calculation", formula=formula)
    s = ET.SubElement(ET.SubElement(r, "worksheets"), "worksheet", name="Chart")
    ET.SubElement(s, "table")
    d = ET.SubElement(ET.SubElement(r, "dashboards"), "dashboard", name="Dashboard")
    ET.SubElement(ET.SubElement(d, "zones"), "zone", name="Chart")
    ET.ElementTree(r).write(path)


class ControlTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "inputs").mkdir()
        source(self.root / "inputs/a.twb")
        source(self.root / "inputs/b.twb", "SUM([key])")
        self.c = Control(self.root)

    def tearDown(self):
        self.c.close()
        self.temp.cleanup()

    def test_inventory_does_not_call_saved_metadata_a_migration(self):
        s = self.c.sync()
        self.assertEqual(s["objects_by_kind"]["workbook"], 2)
        self.assertEqual(s["dashboards_by_state"], {"not_migrated": 2})
        self.assertTrue(
            all(o["source_platform"] == "not_verified" for o in self.c.objects("workbook"))
        )

    def test_human_decision_is_hash_bound_and_durable(self):
        self.c.sync()
        review = next(r for r in self.c.reviews() if r["code"] == "METRIC_DEFINITION_CONFLICT")
        d = self.c.template(review["review_id"])
        d.update(
            action="keep_separate",
            reviewed_by="finance.owner",
            reason="Approved separate definitions",
        )
        d["payload"]["target_names"] = {
            x["source_id"]: "Revenue " + str(i) for i, x in enumerate(review["definitions"])
        }
        result = self.c.apply(d)
        self.assertFalse(result["changes_target"])
        self.c.sync()
        self.assertEqual(len(self.c.overlay()["target_names"]), 2)
        bad = dict(d, source_hashes=["stale"])
        with self.assertRaises(ValueError):
            self.c.apply(bad)
        source(self.root / "inputs/b.twb", "AVG([key])")
        self.c.sync()
        self.assertEqual(self.c.overlay()["target_names"], {})

    def test_arbitrary_sql_or_waiver_does_not_promote_status(self):
        self.c.sync()
        r = self.c.reviews()[0]
        d = self.c.template(r["review_id"])
        d.update(action="execute_sql", reviewed_by="owner", reason="No")
        with self.assertRaises(ValueError):
            self.c.apply(d)

    def test_repeat_sync_preserves_counts_without_duplicate_reviews(self):
        a = self.c.sync()
        b = self.c.sync()
        self.assertEqual(a, b)

    def test_retired_vendor_objects_do_not_reappear_from_retained_journals(self):
        self.c.sync()
        source_hash = self.c.objects("workbook")[0]["source_sha256"]
        d = self.root / "outputs/dashboard/retired"
        d.mkdir(parents=True)
        (d / "dashboard_plan.json").write_text(
            json.dumps(
                {"source_sha256": source_hash, "source_dashboard": "Dashboard", "plan_sha256": "p"}
            )
        )
        (d / "dashboard.json").write_text(
            json.dumps({"dashboard_id": "A" * 32, "plan_sha256": "p"})
        )
        m = self.root / "outputs/mosaic/retired"
        m.mkdir(parents=True)
        (m / "deployment.json").write_text(
            json.dumps({"model_id": "B" * 32, "source_sha256": source_hash, "committed": True})
        )
        self.c.sync()
        self.assertEqual(len(self.c.objects("mosaic_model")), 1)
        r = self.root / "outputs/cleanup"
        r.mkdir()
        (r / "retirement_results.json").write_text(
            json.dumps(
                {"events": [{"id": "A" * 32, "deleted": True}, {"id": "B" * 32, "deleted": True}]}
            )
        )
        self.c.sync()
        self.assertEqual(self.c.objects("mosaic_model"), [])
        self.assertTrue(all(d["state"] == "not_migrated" for d in self.c.objects("dashboard")))

    def test_warehouse_reconciliation_is_not_tableau_or_visual_parity(self):
        self.c.sync()
        wb = self.c.objects("workbook")[0]
        s = wb["source_sha256"]
        p = self.root / "outputs/dashboard/example"
        p.mkdir(parents=True)
        (p / "dashboard_plan.json").write_text(
            json.dumps({"source_sha256": s, "source_dashboard": "Dashboard", "plan_sha256": "plan"})
        )
        (p / "dashboard.json").write_text(
            json.dumps(
                {
                    "dashboard_id": "A" * 32,
                    "plan_sha256": "plan",
                    "binding_scope": "report_local_sql_projection",
                }
            )
        )
        (p / "validation").mkdir()
        (p / "validation/reconciliation.json").write_text(
            json.dumps(
                {
                    "source_sha256": s,
                    "plan_sha256": "plan",
                    "passed": True,
                    "source_tableau_equivalence_verified": False,
                }
            )
        )
        self.c.sync()
        dash = next(d for d in self.c.objects("dashboard") if d["source_sha256"] == s)
        self.assertEqual(dash["state"], "target_verified_source_or_parity_pending")
        self.assertEqual(dash["targets"][0]["numbers"], "warehouse_verified")
        self.assertEqual(dash["targets"][0]["visual_parity"], "not_verified")

    def test_platform_snapshot_replaces_stale_target_presence_without_promoting_acceptance(self):
        self.c.sync()
        source_hash = self.c.objects("workbook")[0]["source_sha256"]
        target = self.root / "outputs/dashboard/stale"
        target.mkdir(parents=True)
        (target / "dashboard_plan.json").write_text(
            json.dumps(
                {"source_sha256": source_hash, "source_dashboard": "Dashboard", "plan_sha256": "p"}
            )
        )
        (target / "dashboard.json").write_text(
            json.dumps({"dashboard_id": "A" * 32, "plan_sha256": "p"})
        )
        self.c.sync()
        self.assertTrue(any(d["targets"] for d in self.c.objects("dashboard")))
        config = self.root / "config"
        config.mkdir()
        snapshot = self.root / "outputs/control/live.json"
        snapshot.write_text(
            json.dumps(
                {
                    "checked_at": "2026-11-17T00:00:00+00:00",
                    "scope": "Visible project objects only",
                    "dashboards": [{"id": "B" * 32, "name": "Actual dashboard"}],
                    "models": [{"id": "C" * 32, "name": "Actual model"}],
                }
            )
        )
        (config / "migration_inventory.json").write_text(
            json.dumps(
                {
                    "input_glob": "inputs/*.twb",
                    "manifests": [],
                    "strategy_snapshot": "outputs/control/live.json",
                }
            )
        )
        self.c.sync()
        self.assertFalse(any(d["targets"] for d in self.c.objects("dashboard")))
        self.assertEqual(self.c.objects("strategy_dashboard")[0]["target_id"], "B" * 32)
        self.assertEqual(self.c.objects("mosaic_model")[0]["name"], "Actual model")
        self.assertTrue(
            all(
                o["state"] == "observed_on_platform"
                for kind in ("strategy_dashboard", "mosaic_model")
                for o in self.c.objects(kind)
            )
        )
        self.assertTrue((target / "dashboard.json").exists())
        before = self.c.objects()
        snapshot.unlink()
        with self.assertRaisesRegex(ValueError, "missing or incomplete"):
            self.c.sync()
        self.assertEqual(self.c.objects(), before)

    def test_saved_live_snapshot_is_read_without_a_config_line(self):
        # A fresh clone has no snapshot and syncs offline.
        self.c.sync()
        self.assertEqual(self.c.objects("strategy_dashboard"), [])
        snapshot = self.root / "outputs/control/strategy-live-inventory.json"
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        snapshot.write_text(
            json.dumps(
                {
                    "checked_at": "2026-11-17T00:00:00+00:00",
                    "scope": "Visible project objects only",
                    "dashboards": [{"id": "B" * 32, "name": "Actual dashboard"}],
                    "models": [],
                }
            )
        )
        self.c.sync()
        self.assertEqual(self.c.objects("strategy_dashboard")[0]["target_id"], "B" * 32)
