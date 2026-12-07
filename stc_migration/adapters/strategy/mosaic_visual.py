"""A native bar whose dataset must reference an accepted cached Mosaic model."""

from stc_migration.domain.source_binding import reference_source
from hashlib import sha256
import json
from stc_migration.adapters.strategy.dashboard import plan_grid
from stc_migration.domain.visual_ir import instructions


def plan_mosaic_visual(
    ir, model, worksheet, dashboard, folder, target_name=None, *, worksheet_only=False
):
    if not all(
        model.get(k) for k in ("committed", "published", "query_verified", "reconciliation_passed")
    ):
        raise ValueError(
            "A published, queried and reconciled Mosaic model is required; no SQL fallback"
        )
    selected = [d for d in ir["dashboards"] if d["name"] == dashboard]
    if len(selected) != 1:
        raise ValueError("Select one source dashboard")
    sheets = [s for s in ir["worksheets"] if s["name"] == worksheet]
    if len(sheets) != 1 or any(m not in ("Bar", "Automatic") for m in sheets[0]["mark_types"]):
        raise ValueError("A native source bar worksheet is required")
    if sheets[0].get("sorts") or any(sheets[0].get("encodings", [])):
        raise ValueError("Additional visual encodings and sorts need a qualified rule")

    def walk(zones):
        for z in zones:
            yield z
            yield from walk(z.get("children", []))

    zones = [z for z in walk(selected[0].get("desktop_zones", [])) if z.get("name")]
    matching_zones = [zone for zone in zones if zone["name"] == worksheet]
    if len(matching_zones) != 1 or (len(zones) != 1 and not worksheet_only):
        raise ValueError("This Mosaic visual adapter requires one worksheet zone")
    zone = matching_zones[0]
    plan = plan_grid(ir, model, worksheet, folder)
    plan.pop("plan_sha256")
    plan.pop("name")
    plan.update(
        revision="visual-bars-v2",
        source_dashboard=dashboard,
        target_mode="mosaic",
        consumes_mosaic_model=True,
        required_binding="published_mosaic_model",
        charts=[
            {
                "source_worksheet": worksheet,
                "title": worksheet,
                "metric_source_id": plan["metrics"][0]["source_id"],
                "metric_name": plan["metrics"][0]["name"],
                "group_name": plan["attribute"]["name"],
                "visualization": "horizontal_bar",
                "source_zone": {k: zone.get(k) for k in ("x", "y", "w", "h")},
            }
        ],
        limitations=[
            "Qualified cached-model single horizontal bar; no SQL fallback",
            "Complete font/layout/interaction parity is not established",
        ],
    )
    plan["ui_instructions"] = instructions(plan)
    if worksheet_only:
        plan["qualification_scope"] = "worksheet_only"
    if target_name:
        plan["target_name"] = target_name
    plan["plan_sha256"] = sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    plan["name"] = (target_name or dashboard) + " " + plan["plan_sha256"][:8]
    return plan
