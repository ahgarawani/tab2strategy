"""Configure workbook migration with local Tableau input and live model discovery."""

from hashlib import sha256

from tab2strategy.adapters.strategy.mosaic_bindings import discover
from tab2strategy.domain.errors import PipelineError
from tab2strategy.interfaces.zoned_workflow import folder_for, plan_zoned, run_zoned
from tab2strategy.adapters.strategy.settings import credentials
from tab2strategy.adapters.tableau.workbook_xml import parse_workbook
from tab2strategy.application.workbook_run import (
    dashboard_sources,
    prepare_dashboard,
    execute_dashboard,
    record_visual_limits,
    record_semantic_evidence,
    run_workbook as migrate_workbook,
)


def execute_zoned_dashboard(pipeline, name, source, row, fingerprint):
    dashboard = row["dashboard"]
    suffix = sha256(dashboard.encode()).hexdigest()[:10]
    child = f"{name[:53]}-{suffix}"
    plan_path = folder_for(pipeline, child) / "plan.json"
    if not plan_path.exists() and not pipeline.ports.credentials(pipeline.root).get(
        "STRATEGY_DASHBOARD_TEMPLATE_ID"
    ):
        raise PipelineError(
            "Configure a blank Grid Strategy template before planning zoned dashboards."
        )
    plan = (
        pipeline.store.read(plan_path)
        if plan_path.exists()
        else plan_zoned(pipeline, source, dashboard, child)
    )
    if (
        plan["source"] != str(source)
        or plan["source_file_sha256"] != fingerprint
        or plan["dashboard"] != dashboard
        or plan["model_id"] not in row["models"]
    ):
        raise PipelineError(
            "Saved zoned plan does not match this workbook revision and live model binding."
        )
    if plan.get("status") == "needs_review":
        return plan
    if not plan["objects"]["reuse"].get("dashboard_template_id"):
        raise PipelineError(
            "Configure a blank Grid Strategy template before executing zoned dashboards."
        )
    row["zoned_run"] = child
    return run_zoned(pipeline, child)


def run_workbook(pipeline, source, name, profiles=None, semantic_evidence=None, *, zoned=False):
    return migrate_workbook(
        pipeline,
        source,
        name,
        profiles,
        semantic_evidence,
        parse_workbook=parse_workbook,
        credentials=credentials,
        discover=discover,
        execute_zoned=execute_zoned_dashboard if zoned else None,
    )
