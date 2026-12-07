"""Deploy a source-derived semantic subset; all exceptions remain in the journal."""

import json
from stc_migration.adapters.strategy.deploy import (
    plan_model,
    Deployment,
    verify_existing,
    guard_existing_plan,
)
from stc_migration.adapters.strategy.model import require
from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.strategy.sdk import connect as connection


def deploy_mosaic(
    *,
    review_overlay,
    path,
    serve_mode,
    experimental_numeric,
    commit,
    output,
    require_existing_model,
    pipeline_cache,
    publish,
    publish_timeout
):
    from stc_migration.adapters.translation.semantic_compiler import run

    settings = load_settings()
    conn = connection(settings)
    try:
        folders = require(
            conn.get(endpoint="/api/folders/myPersonalObjects"), {200}
        ).json()
        folder = next(x["id"] for x in folders if x["name"] == "My Objects")
        overlay = json.loads(review_overlay.read_text()) if review_overlay else None
        plan = plan_model(
            path,
            settings["STRATEGY_WAREHOUSE_DATASOURCE_ID"],
            folder,
            serve_mode=serve_mode,
            naming_overrides=overlay,
            experimental_numeric=experimental_numeric,
        )
        if not commit:
            plan["name"] += "_Contract"
        guard_existing_plan(output, plan)
        run(path, output / "source", "PG_STC_POC")
        from mstrio.project_objects.mosaic_model import list_mosaic_models

        existing = [
            x
            for x in list_mosaic_models(conn, name=plan["name"], to_dictionary=True)
            if x["name"] == plan["name"]
        ]
        worker = Deployment(conn, plan, output)
        if existing:
            if len(existing) != 1:
                raise RuntimeError("Ambiguous target model name")
            if commit and not (output / "deployment.json").exists():
                raise ValueError(
                    "Existing Mosaic model needs verified local binding evidence or a qualified extension profile"
                )
            saved = json.loads((output / "deployment.json").read_text())
            if saved["model_id"] != existing[0]["id"]:
                raise RuntimeError("Existing model ID differs from local journal")
            verify_existing(conn, plan, saved, output)
            worker.state = saved
            worker.state["reused_existing_model"] = True
            worker.checkpoint()
        else:
            if commit or require_existing_model:
                raise ValueError(
                    "Automatic migration requires a verified existing Mosaic model and physical table binding. Use schema onboarding before migration."
                )
            worker.build(commit=commit, pipeline_cache=pipeline_cache)
        if publish and not require_existing_model:
            worker.publish(timeout=publish_timeout)
        if require_existing_model and not worker.state.get("published"):
            raise ValueError(
                "Existing Mosaic model has no verified publication in its journal"
            )
        print(
            json.dumps(
                {
                    "model_id": worker.state["model_id"],
                    "committed": worker.state["committed"],
                    "publish_requested": worker.state.get("publish_requested", False),
                    "attributes": len(worker.state["attributes"]),
                    "metrics": len(worker.state["metrics"]),
                },
                indent=2,
            )
        )
    finally:
        conn.close()
