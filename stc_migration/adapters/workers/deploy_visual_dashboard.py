"""Build a two-metric native dataset/dashboard; chart UI authoring is separate."""

import json
import psycopg
from stc_migration.adapters.translation.dashboard_translation import plan_dashboard
from stc_migration.adapters.strategy.dashboard import GridDeployment
from stc_migration.adapters.strategy.model import require
from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.strategy.sdk import connect as connection


def deploy_visual_dashboard(*, path, dashboard, target_name, output, commit):
    settings = load_settings()
    conn = connection(settings)
    try:
        folders = require(
            conn.get(endpoint="/api/folders/myPersonalObjects"), {200}
        ).json()
        folder = next(f["id"] for f in folders if f["name"] == "My Dashboards")
        reports = next(f["id"] for f in folders if f["name"] == "My Objects")
        plan, ir = plan_dashboard(
            path,
            dashboard,
            settings["STRATEGY_WAREHOUSE_DATASOURCE_ID"],
            folder,
            target_name,
        )
        worker = GridDeployment(conn, plan, output)
        worker.save("source_ir.json", ir)
        if not commit:
            print(json.dumps(plan, indent=2))
            return
        source = plan["report_source"]
        with psycopg.connect(
            host="127.0.0.1",
            port=settings.get("PGHOST_PORT", "54329"),
            dbname=settings.get("PGDATABASE", "stc_poc"),
            user="poc_migration_ro",
            password=settings["POC_READER_PASSWORD"],
        ) as pg:
            with pg.cursor() as cur:
                cur.execute(
                    "SELECT column_name,data_type FROM information_schema.columns WHERE table_schema=%s AND table_name=%s",
                    (source["namespace"], source["table"]),
                )
                types = dict(cur.fetchall())
        for metric in plan["metrics"]:
            for column in metric["required_timestamp_columns"]:
                if types.get(column) != "timestamp without time zone":
                    raise ValueError(
                        "Duration conversion requires verified timestamp without time zone inputs"
                    )
        worker.state["physical_timestamp_types_verified"] = True
        association = (
            "/api/projects/" + settings["STRATEGY_PROJECT_ID"] + "/datasources"
        )
        current = require(conn.get(endpoint=association), {200}).json()["datasources"]
        if source["datasource_id"] not in {d["id"] for d in current}:
            worker.request(
                "patch",
                association,
                {200},
                json={
                    "operationList": [
                        {"op": "add", "path": "/id", "value": source["datasource_id"]}
                    ]
                },
            )
        worker.state["project_datasource_association_verified"] = True
        worker.checkpoint()
        worker.build(reports, settings.get("STRATEGY_DASHBOARD_TEMPLATE_ID"))
    finally:
        conn.close()
    conn = connection(settings)
    try:
        worker.conn = conn
        definition = require(
            conn.get(
                endpoint="/api/v2/dossiers/"
                + worker.state["dashboard_id"]
                + "/definition"
            ),
            {200},
        ).json()
        visuals = [
            v
            for ch in definition["chapters"]
            for pg in ch["pages"]
            for v in pg.get("visualizations", [])
        ]
        if len(visuals) == 1:
            worker.verify()
        else:
            from stc_migration.adapters.strategy.visual_validation import query_charts

            query_charts(worker, plan["attribute"]["column"])
        print(
            json.dumps(
                {
                    "dashboard_id": worker.state["dashboard_id"],
                    "report_id": worker.state["report_id"],
                    "metrics": [m["name"] for m in plan["metrics"]],
                },
                indent=2,
            )
        )
    finally:
        conn.close()
