"""Assess physical bindings and execute each qualified dashboard in a workbook."""

from hashlib import sha256
import re

from tab2strategy.domain.errors import PipelineError
from tab2strategy.domain.formulas import IDENTIFIER
from tab2strategy.domain.model_bindings import matching_models

MEASURE_REFERENCE = re.compile(r"\[([^\]]+)\]\.\[usr:([^:\]]+):[^\]]+\]")


def dashboard_sources(inventory, dashboard):
    """Resolve only the datasource references made by the page's worksheets."""
    sheets = {sheet["name"]: sheet for sheet in inventory["worksheets"]}
    names = [name for name in dashboard["worksheets"] if name in sheets]
    source_ids = {
        key
        for name in names
        for key in sheets[name]["datasource_ids"]
        if key.lower() not in ("parameters", "parameter")
    }
    sources = {source["id"]: source for source in inventory["datasources"]}
    if (
        not names
        or not source_ids
        or source_ids - sources.keys()
        or any(not sheets[name]["datasource_ids"] for name in names)
    ):
        raise PipelineError("The dashboard has unresolved worksheet datasource references")
    return names, [sources[key] for key in sorted(source_ids)]


def prepare_dashboard(inventory, dashboard, bindings, settings):
    names, sources = dashboard_sources(inventory, dashboard)
    row = {
        "dashboard": dashboard["name"],
        "worksheets": names,
        "source_tables": sorted({source["table"] for source in sources if source["table"]}),
    }
    pg_database = settings.get("PGDATABASE", "tab2strategy")
    if any(
        source["connection"].get("class") != "postgres"
        or source["connection"].get("dbname") != pg_database
        or not source["table"]
        or source["custom_sql"]
        or source["joins"]
        for source in sources
    ):
        return {
            **row,
            "models": [],
            "status": "needs_review",
            "reason": "A direct physical table binding to the configured PostgreSQL warehouse could not be established.",
        }
    candidates = matching_models(
        bindings, settings.get("STRATEGY_WAREHOUSE_DATASOURCE_ID"), row["source_tables"]
    )
    if not candidates:
        return {
            **row,
            "models": [],
            "status": "needs_review",
            "reason": "No verified existing Mosaic table binding for "
            + ", ".join(row["source_tables"])
            + " on the configured warehouse datasource.",
        }
    return {
        **row,
        "models": candidates,
        "status": "needs_reference",
        "reason": "Existing Mosaic binding found. Supply a mixed migration profile with genuine Tableau references.",
    }


def execute_dashboard(pipeline, run_name, source, item, profile):
    path = pipeline.path(profile)
    base = pipeline.path(pipeline.store.read(path)["base_model"])
    model = pipeline.store.read(base / "deployment.json")["model_id"]
    if model not in item["models"]:
        raise PipelineError(
            "The profile model has no verified live binding for all source tables on this dashboard."
        )
    suffix = sha256(item["dashboard"].encode()).hexdigest()[:10]
    child = f"{run_name[:53]}-{suffix}"
    item["run"] = child
    journal = pipeline.folder(child) / "run.json"
    try:
        if not journal.exists():
            pipeline.plan(
                source,
                child,
                dashboard=item["dashboard"],
                route="mixed",
                validation=path,
                publish=False,
            )
        _, spec, _ = pipeline.load(child)
        if (
            spec["source_original"] != str(source)
            or spec["dashboard"] != item["dashboard"]
            or spec["validation_profile_original"]["sha256"] != pipeline.store.digest(path)
            or spec["validation_profile_original"]["path"] != str(path)
        ):
            raise PipelineError(
                "The dashboard run already belongs to different inputs. Choose a new workbook run name."
            )
        state = pipeline.run(child)
    except Exception:
        if journal.exists():
            recorded = pipeline.store.read(journal)
            if recorded["status"] == "needs_review":
                return "needs_review", recorded["error"]
        raise
    if state["status"] == "succeeded":
        return (
            "succeeded",
            "The configured checks passed. See the saved target and acceptance evidence.",
        )
    failed = next((stage for stage in state["stages"] if stage.get("diagnostic")), {})
    return state["status"], failed.get("diagnostic") or "See the dashboard run stage evidence."


def record_visual_limits(inventory, dashboard, item):
    actions = [
        action
        for action in inventory.get("actions", [])
        if action["source"].get("dashboard") == dashboard["name"]
    ]
    if len(item["worksheets"]) <= 4 and not actions:
        return
    reason = []
    if len(item["worksheets"]) > 4:
        reason.append(
            f"The layout contains {len(item['worksheets'])} worksheets. "
            "The qualified mixed recipe supports up to four equally sized tiles in one row."
        )
    if actions:
        reason.append("Dashboard actions require target interaction validation.")
    item.update(status="needs_review", reason=" ".join(reason), actions=actions)
    sheets = {sheet["name"]: sheet for sheet in inventory["worksheets"]}
    formulas = {
        (field["datasource"], field["source_name"].strip("[]")): field["formula"]
        for field in inventory["fields"]
        if field["formula"]
    }
    item["worksheet_reasons"] = {}
    for name in item["worksheets"]:
        sheet = sheets[name]
        marks = sheet["mark_types"]
        if marks == ["Text"] and not sheet["rows_expression"] and not sheet["columns_expression"]:
            detail = "The dashboard requires a qualified KPI card recipe."
        elif marks in (["Line"], ["Area"]):
            detail = (
                "The dashboard requires a qualified time-series recipe and date-grain verification."
            )
        else:
            detail = (
                "The worksheet requires authoring and validation in the original dashboard layout."
            )
        expressions = [
            sheet["rows_expression"],
            sheet["columns_expression"],
            *(encoding.get("column") for encoding in sheet["encodings"]),
        ]
        used = [
            formula
            for expression in expressions
            if expression
            for key in MEASURE_REFERENCE.findall(expression)
            if (formula := formulas.get(key))
        ]
        if any("[Parameters]." in expression for expression in expressions + used if expression):
            detail += " Verify parameter behavior with source and target renders."
        elif any("DATEDIFF(" in formula.upper() for formula in used):
            detail += " Verify timestamp boundaries and unresolved-ticket handling."
        item["worksheet_reasons"][name] = detail


def record_semantic_evidence(pipeline, folder, item, source_sha):
    evidence = []
    for table in item["source_tables"]:
        parts = table.split(".")
        if len(parts) != 2 or any(not IDENTIFIER.fullmatch(part) for part in parts):
            raise PipelineError(
                "Semantic evidence requires a plain PostgreSQL schema and table name."
            )
        path = folder / table / "reconciliation.json"
        if not path.is_file():
            continue
        report = pipeline.store.read(path)
        state = pipeline.store.read(path.with_name("deployment.json"))
        if (
            report["source_sha256"] != source_sha
            or report["table"] != table
            or report["model_id"] not in item["models"]
            or state["model_id"] != report["model_id"]
            or report["plan_sha256"] != state["plan_sha256"]
            or not state["published"]
        ):
            raise PipelineError(
                "Semantic evidence does not match the workbook revision and live model binding."
            )
        checks = report["checks"]
        display = path.relative_to(pipeline.root) if path.is_relative_to(pipeline.root) else path
        evidence.append(
            {
                "table": table,
                "model_id": report["model_id"],
                "evidence": str(display),
                "warehouse_verified": [
                    metric["name"]
                    for metric in state["metrics"]
                    if len(checks) >= 2
                    and not report.get("errors")
                    and all(
                        group.get(metric["name"], {}).get("mismatches") == []
                        for group in checks.values()
                    )
                ],
                "exceptions": report["exceptions"],
                "errors": report.get("errors", {}),
            }
        )
    item["semantic_evidence"] = evidence


def run_workbook(
    pipeline,
    source,
    name,
    profiles=None,
    semantic_evidence=None,
    *,
    parse_workbook,
    credentials,
    discover,
    execute_zoned=None,
):
    source = pipeline.path(source)
    inventory = parse_workbook(source)
    fingerprint = pipeline.store.digest(source)
    if not inventory["dashboards"]:
        raise PipelineError("The source workbook has no dashboards.")
    if profiles is not None and (
        not isinstance(profiles, dict)
        or any(not isinstance(path, str) or not path for path in profiles.values())
    ):
        raise PipelineError(
            "Profiles must be a JSON object mapping dashboard names to profile paths."
        )
    profiles = profiles or {}
    names = [dashboard["name"] for dashboard in inventory["dashboards"]]
    if len(set(names)) != len(names) or set(profiles) - set(names):
        raise PipelineError(
            "Dashboard names must be unique and all profile keys must match source dashboards."
        )

    pipeline.folder(name)  # Validate the identifier before creating an evidence path.
    folder = pipeline.root / "outputs/workbook_runs" / name
    target = folder / "result.json"
    settings = credentials(pipeline.root)
    with pipeline.store.locked(folder):
        previous = pipeline.store.read(target) if target.exists() else None
        if previous and (
            previous["source"] != str(source)
            or previous["source_sha256"] != inventory["workbook_sha256"]
            or previous.get("source_file_sha256", fingerprint) != fingerprint
            or previous["profiles"] != profiles
            or previous.get("zoned", False) != (execute_zoned is not None)
        ):
            raise PipelineError(
                "This workbook run name already belongs to another source revision or profile set."
            )
        report = {
            "name": name,
            "source": str(source),
            "source_sha256": inventory["workbook_sha256"],
            "source_file_sha256": fingerprint,
            "profiles": profiles,
            "zoned": execute_zoned is not None,
            "checked_at": pipeline.store.now(),
            "status": "running",
            "dashboards": [],
        }
        result = report["dashboards"]
        pipeline.store.write(target, report)
        try:
            if not settings.get("STRATEGY_WAREHOUSE_DATASOURCE_ID"):
                raise PipelineError(
                    "Configure STRATEGY_WAREHOUSE_DATASOURCE_ID to verify existing Mosaic table bindings."
                )
            report["models_checked"], report["mosaic_tables"] = discover(settings)
        except Exception as error:
            report.update(status="failed", error=pipeline.console.redact(str(error)))
            pipeline.store.write(target, report)
            raise
        for dashboard in inventory["dashboards"]:
            row = {
                "dashboard": dashboard["name"],
                "worksheets": dashboard["worksheets"],
                "status": "needs_review",
            }
            try:
                row = prepare_dashboard(inventory, dashboard, report["mosaic_tables"], settings)
                profile = profiles.get(dashboard["name"])
                if row["models"] and profile:
                    if pipeline.store.digest(source) != fingerprint:
                        raise PipelineError(
                            "Source workbook changed during binding discovery. Start a new run for the saved revision."
                        )
                    row["status"], row["reason"] = execute_dashboard(
                        pipeline, name, source, row, profile
                    )
                elif row["models"] and execute_zoned:
                    if pipeline.store.digest(source) != fingerprint:
                        raise PipelineError(
                            "Source workbook changed during discovery. Start a new run."
                        )
                    result_zoned = execute_zoned(pipeline, name, source, row, fingerprint)
                    if result_zoned.get("dashboard_id"):
                        row["dashboard_id"] = result_zoned["dashboard_id"]
                    if result_zoned["status"] == "succeeded":
                        row.update(
                            status="target_verified_source_or_parity_pending",
                            reason="Native dashboard saved and checked. Tableau parity evidence is pending.",
                        )
                    else:
                        row.update(status=result_zoned["status"], reason=result_zoned["reason"])
                elif len(row["models"]) > 1:
                    row.update(
                        status="needs_review",
                        reason="Multiple Mosaic models contain the source tables. Select one in the migration profile.",
                    )
                elif row["models"]:
                    record_visual_limits(inventory, dashboard, row)
                if row["models"] and semantic_evidence:
                    record_semantic_evidence(
                        pipeline,
                        pipeline.path(semantic_evidence),
                        row,
                        inventory["workbook_sha256"],
                    )
            except Exception as error:
                attempt = (
                    pipeline.store.read(pipeline.folder(row["run"]) / "run.json")
                    if row.get("run")
                    else {}
                )
                row.update(
                    status=(attempt or {}).get("status")
                    if (attempt or {}).get("status") in ("failed", "interrupted")
                    else "needs_review",
                    reason=pipeline.console.redact(str(error)),
                )
            result.append(row)
            pipeline.store.write(target, report)
        report["status"] = (
            "succeeded" if all(row["status"] == "succeeded" for row in result) else "incomplete"
        )
        pipeline.store.write(target, report)
    return report
