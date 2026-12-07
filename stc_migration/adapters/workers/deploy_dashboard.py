"""Create a persistent native grid from one bounded Tableau worksheet."""

import json
from stc_migration.adapters.strategy.dashboard import (
    plan_grid,
    plan_sql_projection,
    GridDeployment,
)
from stc_migration.adapters.strategy.model import require
from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.strategy.sdk import connect as connection


def deploy_dashboard(*, deployment, worksheet, report_mode, output, commit):
    model = json.loads((deployment / "deployment.json").read_text())
    ir = json.loads((deployment / "source/workbook_ir.json").read_text())
    settings = load_settings()
    conn = connection(settings)
    try:
        folders = require(
            conn.get(endpoint="/api/folders/myPersonalObjects"), {200}
        ).json()
        folder = next(f["id"] for f in folders if f["name"] == "My Dashboards")
        report_folder = next(f["id"] for f in folders if f["name"] == "My Objects")
        plan = plan_grid(ir, model, worksheet, folder)
        if report_mode == "sql-projection":
            semantic_plan = json.loads((deployment / "plan.json").read_text())
            plan = plan_sql_projection(plan, semantic_plan, ir)
        worker = GridDeployment(conn, plan, output)
        if not commit:
            print(json.dumps({"plan": plan, "committed": False}, indent=2))
            return
        if report_mode == "mosaic" and (
            not model.get("published")
            or not model.get("query_verified")
            or not model.get("reconciliation_passed")
        ):
            raise ValueError(
                "This adapter requires a published, queried and reconciled in-memory model"
            )
        if report_mode == "sql-projection":
            path = "/api/projects/" + settings["STRATEGY_PROJECT_ID"] + "/datasources"
            current = require(conn.get(endpoint=path), {200}).json()
            items = (
                current.get("datasources", current.get("dataSources", []))
                if isinstance(current, dict)
                else current
            )
            did = plan["report_source"]["datasource_id"]
            if did not in {d["id"] for d in items}:
                worker.request(
                    "patch",
                    path,
                    {200},
                    json={
                        "operationList": [{"op": "add", "path": "/id", "value": did}]
                    },
                )
            worker.state["project_datasource_association_verified"] = True
            worker.checkpoint()
        worker.build(report_folder)
    finally:
        conn.close()
    conn = connection(settings)
    try:
        worker.conn = conn
        worker.verify()
        print(json.dumps(worker.state, indent=2))
    finally:
        conn.close()
