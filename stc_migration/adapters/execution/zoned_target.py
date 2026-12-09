"""Durable offline planning and deterministic execution for native zoned dashboards."""

from hashlib import sha256
import json
import re

from stc_migration.adapters.strategy.settings import credentials
from stc_migration.domain.workbook import normalize
from stc_migration.adapters.strategy.mosaic_bindings import direct_table_binding
from stc_migration.adapters.strategy.onboarded_metrics import implicit_metric_id
from stc_migration.adapters.evidence.run_store import PipelineError, read
from stc_migration.adapters.strategy.model import require
from stc_migration.adapters.strategy.sdk import connect
from stc_migration.application.workbook_run import dashboard_sources
from stc_migration.adapters.translation.zoned_dashboard import compile_zones, save_model_dashboard


def model_bindings(
    root, source_file, inventory, page, datasource_id, *, worksheet=None, partial=False
):
    if worksheet is not None:
        page = {**page, "worksheets": [worksheet]}
    _, sources = dashboard_sources(inventory, page)
    if len(sources) != 1:
        raise PipelineError("This route requires exactly one direct PostgreSQL datasource.")
    source = sources[0]
    settings = credentials(root)
    if (
        source["connection"].get("class") != "postgres"
        or source["connection"].get("dbname") != settings.get("PGDATABASE", "stc_poc")
        or not source["table"]
        or source["joins"]
        or source["custom_sql"]
    ):
        raise PipelineError(
            "This dashboard requires a direct binding to the configured PostgreSQL source."
        )
    fields = {
        (field.source_name.strip("[]"), field.formula): field
        for field in normalize(inventory).fields
        if field.datasource_id == source["id"]
    }
    matches = {}
    rejected = set()
    for path in (root / "outputs/mosaic").glob("**/deployment.json"):
        prior = read(path)
        definition = path.with_name("plan.json")
        if (
            not definition.is_file()
            or not prior.get("reconciliation_passed")
            or not prior.get("published")
        ):
            continue
        model = read(definition)
        if (
            model.get("adapter_revision") != "onboarded-metrics-v1"
            or prior.get("plan_sha256") != model["plan_sha256"]
            or (model["namespace"] + "." + model["table"], model["datasource_id"])
            != (source["table"], datasource_id)
        ):
            continue
        attributes = []
        for attribute in prior["attributes"]:
            field = fields.get((attribute["column"], None))
            if field and field.datatype == attribute["datatype"]:
                attributes.append({**attribute, "source_id": field.id})
        saved_metrics = {m["source_id"]: m for m in model["metrics"]}
        bound, refs = [], []
        for metric in prior["metrics"]:
            formula = saved_metrics[metric["source_id"]]["source_formula"]
            if saved_metrics[metric["source_id"]].get("implicit"):
                # Tableau's own aggregation of a column, e.g. SUM([qty_ordered]).
                derivation = metric["source_id"].rsplit(":", 1)[1]
                column = re.fullmatch(r"[A-Z]+[(][[](.+)[]][)]", formula)
                field = column and fields.get((column[1], None))
                if field:
                    source_id = implicit_metric_id(field.id, derivation)
                    bound.append({**metric, "source_id": source_id})
                    refs.append({**saved_metrics[metric["source_id"]], "source_id": source_id})
                continue
            hits = [
                f
                for (_, calculation), f in fields.items()
                if f.caption == metric["name"] and calculation == formula
            ]
            if len(hits) == 1:
                bound.append({**metric, "source_id": hits[0].id})
                refs.append({**saved_metrics[metric["source_id"]], "source_id": hits[0].id})
        current = inventory["workbook_sha256"]
        state = {**prior, "source_sha256": current, "attributes": attributes, "metrics": bound}
        reference = {**model, "source_sha256": current, "metrics": refs}
        try:
            compile_zones(
                source_file,
                state,
                page["name"],
                "0" * 32,
                worksheet=worksheet,
                preview_only=True,
                partial=partial,
            )
        except ValueError as error:
            rejected.add(str(error))
            continue
        except KeyError:
            continue
        matches[prior["model_id"]] = {
            "path": str(path.parent),
            "state": state,
            "reference": reference,
            "table": source["table"],
        }
    if not matches and len(rejected) == 1:
        raise PipelineError(next(iter(rejected)))
    if len(matches) != 1:
        raise PipelineError(
            "Select a page whose physical fields and Tableau formulas match one reconciled Mosaic model."
        )
    return next(iter(matches.values()))


def create_verified_dashboard(
    settings, source, name, spec, model, original, out, verified, created
):
    conn = connect(settings)
    try:
        base = f"/api/model/dataModels/{spec['model_id']}"
        detail = require(conn.get(endpoint=base + "/tables/" + model["table_id"]), {200}).json()
        if direct_table_binding(detail) != (
            settings["STRATEGY_WAREHOUSE_DATASOURCE_ID"].upper(),
            spec["table"],
        ):
            raise PipelineError("The live Mosaic physical table binding differs from the plan.")
        used_metrics = {chart["metric_id"] for chart in spec["charts"]}
        for metric in model["metrics"]:
            if metric["id"] not in used_metrics:
                continue
            live = require(conn.get(endpoint=base + "/metrics/" + metric["id"]), {200}).json()
            retained = read(original / (metric["id"] + ".json"))
            if live.get("dataType") != retained.get("dataType") or (
                live["expression"]["text"],
                live["information"]["name"],
            ) != (retained["expression"]["text"], retained["information"]["name"]):
                raise PipelineError(
                    f"Live Mosaic metric {metric['name']} differs from its verified definition."
                )
        verified()
        folders = require(conn.get(endpoint="/api/folders/myPersonalObjects"), {200}).json()
        folder = next(item["id"] for item in folders if item["name"] == "My Dashboards")
        plan = compile_zones(
            source,
            model,
            spec["dashboard"],
            folder,
            worksheet=spec.get("worksheet"),
            partial=spec.get("partial", False),
        )
        if (plan["charts"], plan["filters"], plan["canvas"]) != (
            spec["charts"],
            spec["actions"],
            spec["canvas"],
        ):
            raise PipelineError("The current compiler output differs from the approved plan.")
        plan.pop("plan_sha256")
        plan["name"] = spec.get("target_name", spec["dashboard"] + " - " + name)
        plan["plan_sha256"] = sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
        template = (
            spec.get("objects", {})
            .get("reuse", {})
            .get("dashboard_template_id", settings.get("STRATEGY_DASHBOARD_TEMPLATE_ID"))
        )
        target = save_model_dashboard(conn, plan, out, template)
        created(target)
    finally:
        conn.close()
