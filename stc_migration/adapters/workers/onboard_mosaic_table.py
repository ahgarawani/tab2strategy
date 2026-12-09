"""Explicitly onboard an unmodeled PostgreSQL table and its physical attributes."""

from hashlib import sha256
import json

from stc_migration.domain.formulas import IDENTIFIER
from stc_migration.domain.workbook import normalize
from stc_migration.adapters.strategy.mosaic_bindings import (
    direct_table_binding,
    inventory_bindings,
    matching_models,
)
from stc_migration.adapters.evidence.run_store import locked, write
from stc_migration.adapters.strategy.deploy import (
    Deployment,
    guard_existing_plan,
    verify_existing,
)
from stc_migration.adapters.strategy.model import require
from stc_migration.adapters.tableau.workbook_xml import parse_workbook
from stc_migration.adapters.strategy.settings import worker_settings as load_settings
from stc_migration.adapters.strategy.sdk import connect as connection


# Columns Tableau adds itself (newer versions); they are not warehouse columns.
TABLEAU_INTERNAL = "[__tableau_internal"


def make_plan(workbook, table, datasource, folder, database, label, serve_mode="in_memory"):
    sources = [source for source in workbook.sources if source.table == table]
    if len(sources) != 1:
        raise ValueError("Select one unambiguous workbook source table")
    source = sources[0]
    namespace, separator, name = table.partition(".")
    if (
        not separator
        or source.connection.get("class") != "postgres"
        or source.joins
        or source.custom_sql
        or source.connection.get("dbname") != database
        or not all(IDENTIFIER.fullmatch(value) for value in (namespace, name))
    ):
        raise ValueError("Onboarding accepts one direct PostgreSQL table")
    fields = [
        {
            "source_id": field.id,
            "column": field.source_name.strip("[]"),
            "name": "src_" + field.source_name.strip("[]"),
            "datatype": field.datatype,
        }
        for field in workbook.fields
        if field.datasource_id == source.id
        and not field.formula
        and not field.source_name.startswith(TABLEAU_INTERNAL)
        # Tableau's own fields, such as [:Measure Names], are not columns.
        and not field.source_name.startswith("[:")
        # A hidden field Tableau left out of the extract cannot be a column of the copy.
        and not (field.hidden and not IDENTIFIER.fullmatch(field.source_name.strip("[]")))
    ]
    if not fields or any(not IDENTIFIER.fullmatch(field["column"]) for field in fields):
        raise ValueError("Onboarding requires directly bound physical fields")
    plan = {
        "adapter_revision": "explicit-postgres-onboarding-v1",
        "source_sha256": workbook.source_sha256,
        "datasource_id": datasource,
        "folder_id": folder,
        "namespace": namespace,
        "table": name,
        "attributes": fields,
        "metrics": [],
        "exceptions": [],
        "serve_mode": serve_mode,
    }
    digest = sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    plan.update(
        plan_sha256=digest,
        name=f"{label} {namespace} {name} {digest[:8]}",
        description="Operator-authorized physical source onboarding " + digest,
    )
    return plan


def onboard(conn, plan, output):
    from mstrio.project_objects.mosaic_model import list_mosaic_models

    journal = output / "deployment.json"
    guard_existing_plan(output, plan)
    worker = Deployment(conn, plan, output)
    if journal.exists():
        saved = json.loads(journal.read_text())
        verify_existing(conn, plan, saved, output)
        worker.state = saved
    else:
        models = list_mosaic_models(conn, to_dictionary=True, limit=None)
        existing = matching_models(
            inventory_bindings(conn, models),
            plan["datasource_id"],
            [plan["namespace"] + "." + plan["table"]],
        )
        if existing or any(model["name"] == plan["name"] for model in models):
            raise ValueError(
                "A Mosaic model already defines this physical table. Review its binding before reuse."
            )
        worker.build(commit=True)
    verify_existing(conn, plan, worker.state, output)
    endpoint = f"/api/model/dataModels/{worker.state['model_id']}/tables/{worker.state['table_id']}"
    table = require(conn.get(endpoint=endpoint), {200}).json()
    if direct_table_binding(table) != (
        plan["datasource_id"].upper(),
        plan["namespace"] + "." + plan["table"],
    ):
        raise ValueError("Published model does not bind the expected PostgreSQL table")
    worker.state["physical_binding_verified"] = True
    worker.checkpoint()
    worker.publish()
    return worker.state


def onboard_mosaic_table(*, source, selected_table, label, selected_output, serve_mode="in_memory"):
    workbook = normalize(parse_workbook(source))
    settings = load_settings()
    conn = connection(settings)
    try:
        folders = require(conn.get(endpoint="/api/folders/myPersonalObjects"), {200}).json()
        folder = next(item["id"] for item in folders if item["name"] == "My Objects")
        for table in selected_table:
            plan = make_plan(
                workbook,
                table,
                settings["STRATEGY_WAREHOUSE_DATASOURCE_ID"],
                folder,
                settings.get("PGDATABASE", "stc_poc"),
                label or source.stem.split()[0],
                serve_mode,
            )
            output = selected_output / table
            with locked(output):
                if not (output / "plan.json").exists():
                    write(output / "plan.json", plan)
                state = onboard(conn, plan, output)
                print(
                    json.dumps(
                        {
                            "table": table,
                            "model_id": state["model_id"],
                            "attributes": len(state["attributes"]),
                            "metrics": len(state["metrics"]),
                            "published": state["published"],
                        }
                    ),
                    flush=True,
                )
    finally:
        conn.close()
