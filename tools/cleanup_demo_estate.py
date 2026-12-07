"""Retire explicitly inventoried POC targets, preserving named keep objects and audit files.

Use only after a reviewed exact-ID plan. No name-wide deletion or cascade flag.
"""

import argparse, json, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.strategy.sdk import connect as connection
from mstrio.project_objects.dashboard import Dashboard
from mstrio.project_objects.mosaic_model import MosaicModel
from mstrio.object_management import Object
from mstrio.types import ObjectTypes


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--commit", action="store_true")
    args = p.parse_args()
    plan = json.loads(args.plan.read_text())
    out = ROOT / "outputs/cleanup"
    out.mkdir(exist_ok=True)
    events = []
    journal = out / "retirement_results.json"
    if journal.exists():
        events = json.loads(journal.read_text())["events"]
    if not args.commit:
        print(json.dumps(plan, indent=2))
        return
    c = connection(load_settings())

    def record(item, **result):
        events.append({**item, **result, "at": datetime.now(timezone.utc).isoformat()})
        journal.write_text(
            json.dumps(
                {
                    "scope": "Exact-ID authorized POC cleanup; unrelated sample content preserved",
                    "events": events,
                },
                indent=2,
            )
            + "\n"
        )

    try:
        # Refuse a plan that would destroy a retained identity.
        keep = set(plan["keep_dashboard_ids"] + plan["keep_model_ids"])
        if any(o["id"] in keep for o in plan["retire"]):
            raise ValueError("Retirement overlaps keep set")
        for item in plan["retire"]:
            id, kind = item["id"], item["kind"]
            if any(e["id"] == id and e.get("deleted") for e in events):
                continue
            if not item.get("evidence_path") or not (ROOT / item["evidence_path"]).is_file():
                raise ValueError("Missing local ownership evidence")
            info = c.get(
                endpoint="/api/objects/" + id, params={"type": 55 if kind == "dashboard" else 3}
            )
            if info.status_code == 404:
                record(item, deleted=False, status="already_absent_verified")
                continue
            if not info.ok:
                record(
                    item, deleted=False, status="inspection_failed", http_status=info.status_code
                )
                continue
            (out / ("object_" + id + ".json")).write_text(json.dumps(info.json(), indent=2) + "\n")
            # Read and retain current object info before any deletion.
            obj = (
                Dashboard(c, id=id)
                if kind == "dashboard"
                else MosaicModel(c, id=id)
                if kind == "model"
                else Object(c, type=ObjectTypes.REPORT_DEFINITION, id=id)
            )
            dependencies = obj.list_dependents(to_dictionary=True)
            (out / ("dependents_" + id + ".json")).write_text(
                json.dumps(dependencies, indent=2, default=str) + "\n"
            )
            if dependencies:
                record(
                    item,
                    deleted=False,
                    status="blocked_by_dependents",
                    dependents=[{"id": d.get("id"), "name": d.get("name")} for d in dependencies],
                )
                continue
            record(item, deleted=False, status="delete_pending")
            try:
                deleted = obj.delete(force=True)
                record(
                    item, deleted=bool(deleted), status="deleted" if deleted else "delete_failed"
                )
                print(kind, id, "deleted" if deleted else "failed", flush=True)
            except Exception as error:
                record(
                    item,
                    deleted=False,
                    status="outcome_requires_inspection",
                    error_type=type(error).__name__,
                )
                raise RuntimeError(
                    "Cleanup stopped; inspect retirement journal before retrying"
                ) from None
    finally:
        c.close()


if __name__ == "__main__":
    main()
