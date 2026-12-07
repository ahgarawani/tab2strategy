"""Apply a Tableau metric delta to the Mosaic model from an existing deployment."""

from stc_migration.workspace import DEFAULT_WORKSPACE
import json

ROOT = DEFAULT_WORKSPACE
from stc_migration.adapters.strategy.mosaic_extension import apply_extension, plan_extension
from stc_migration.adapters.evidence.run_store import locked, write
from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.strategy.sdk import connect as connection


def extend_mosaic(*, existing, previous_extension, source, replace, output, commit):
    base_plan = json.loads((existing / "plan.json").read_text())
    base_state = json.loads((existing / "deployment.json").read_text())
    revision = (
        json.loads((previous_extension / "deployment.json").read_text())
        if previous_extension
        else None
    )
    plan, ir = plan_extension(source, base_plan, base_state, revision, replace)
    with locked(output):
        if commit:
            settings = load_settings()
            if plan["datasource_id"] != settings["STRATEGY_WAREHOUSE_DATASOURCE_ID"]:
                raise ValueError(
                    "Configured datasource differs from the approved model binding"
                )
            with locked(ROOT / "outputs/model_locks" / plan["model_id"]):
                conn = connection(settings)
                try:
                    worker = apply_extension(
                        conn,
                        plan,
                        existing,
                        base_plan,
                        base_state,
                        output,
                        previous_extension,
                    )
                    worker.publish(timeout=300)
                finally:
                    conn.close()
            write(output / "source_ir.json", ir)
            print(
                json.dumps(
                    {
                        "model_id": worker.state["model_id"],
                        "metric_ids": {
                            m["name"]: m["id"] for m in worker.state["metrics"]
                        },
                        "published": worker.state["published"],
                    },
                    indent=2,
                )
            )
        else:
            write(output / "extension_preview.json", plan)
            write(output / "source_ir.json", ir)
            print(
                json.dumps(
                    {
                        "model_id": plan["model_id"],
                        "metrics": {m["name"]: m["action"] for m in plan["metrics"]},
                    },
                    indent=2,
                )
            )
