"""Compile a fixed Tableau dashboard and create a native Mosaic-bound authoring draft."""

import json

from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.strategy.sdk import connect as connection
from stc_migration.adapters.evidence.run_store import locked, read
from stc_migration.adapters.strategy.model import require
from stc_migration.adapters.translation.zoned_dashboard import compile_zones, save_model_dashboard


def deploy_zoned_dashboard(*, selected_model, source, dashboard, output):
    settings = load_settings()
    conn = connection(settings)
    try:
        model = read(selected_model / "deployment.json")
        folders = require(
            conn.get(endpoint="/api/folders/myPersonalObjects"), {200}
        ).json()
        folder = next(item["id"] for item in folders if item["name"] == "My Dashboards")
        plan = compile_zones(source, model, dashboard, folder)
        with locked(output):
            state = save_model_dashboard(
                conn, plan, output, settings.get("STRATEGY_DASHBOARD_TEMPLATE_ID")
            )
        print(
            json.dumps(
                {
                    "dashboard_id": state["dashboard_id"],
                    "visuals_planned": len(plan["charts"]),
                },
                indent=2,
            )
        )
    finally:
        conn.close()
