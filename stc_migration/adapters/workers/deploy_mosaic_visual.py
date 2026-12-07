"""Create a genuine native bar dataset bound to a required Mosaic model; no SQL fallback."""

import json
from stc_migration.adapters.strategy.mosaic_visual import plan_mosaic_visual
from stc_migration.domain.workbook import normalize
from stc_migration.adapters.tableau.workbook_xml import parse_workbook
from dataclasses import asdict
from stc_migration.adapters.strategy.dashboard import GridDeployment
from stc_migration.adapters.strategy.model import require
from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.strategy.sdk import connect as connection


def deploy_mosaic_visual(
    *,
    deployment,
    source,
    worksheet_only,
    target_name,
    worksheet,
    source_dashboard,
    output,
    commit
):
    model = json.loads((deployment / "deployment.json").read_text())
    semantic = json.loads((deployment / "plan.json").read_text())
    if semantic.get("serve_mode") != "in_memory":
        raise ValueError("This consumer requires a published in-memory model")
    ir = (
        asdict(normalize(parse_workbook(source)))
        if source
        else json.loads((deployment / "source/workbook_ir.json").read_text())
    )
    if not all(
        model.get(k)
        for k in ("committed", "published", "query_verified", "reconciliation_passed")
    ):
        raise ValueError("Qualify the required cached Mosaic model first")
    settings = load_settings()
    c = connection(settings)
    try:
        folders = require(
            c.get(endpoint="/api/folders/myPersonalObjects"), {200}
        ).json()
        ids = {f["name"]: f["id"] for f in folders}
        if worksheet_only and not target_name:
            target_name = worksheet + " (worksheet qualification)"
        plan = plan_mosaic_visual(
            ir,
            model,
            worksheet,
            source_dashboard,
            ids["My Dashboards"],
            target_name,
            worksheet_only=worksheet_only,
        )
        worker = GridDeployment(c, plan, output)
        worker.save("source_ir.json", ir)
        if not commit:
            print(json.dumps(plan, indent=2))
            return
        worker.build(ids["My Objects"], settings.get("STRATEGY_DASHBOARD_TEMPLATE_ID"))
        definition = require(
            c.get(
                endpoint="/api/v2/dossiers/"
                + worker.state["dashboard_id"]
                + "/definition"
            ),
            {200},
        ).json()
        if {d["id"] for d in definition["datasets"]} != {worker.state["report_id"]}:
            raise ValueError("Saved dashboard does not reference its planned report")
        # Library's dataset is the saved report; that report must reference the
        # model and retain its attribute/metric IDs. Verify the entire chain.
        report = require(
            c.get(
                endpoint="/api/model/reports/" + worker.state["report_id"],
                params={"showExpressionAs": "tree"},
            ),
            {200},
        ).json()
        worker.bind_report(report)
        worker.state["required_mosaic_dependency_verified"] = True
        worker.checkpoint()
        print(
            json.dumps(
                {
                    "dashboard_id": worker.state["dashboard_id"],
                    "model_id": model["model_id"],
                    "consumes_mosaic_model": True,
                },
                indent=2,
            )
        )
    finally:
        c.close()
