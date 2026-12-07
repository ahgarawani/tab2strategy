"""Application use case for Mosaic model reconciliation."""

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Callable

from .ports import ModelQuery, WarehouseQuery

from stc_migration.domain.formulas import IDENTIFIER
from stc_migration.application.reconciliation import (
    MOSAIC_TABLEAU_HEADER_ERROR,
    MOSAIC_TABLEAU_SHAPE_ERROR,
    reconcile_metric_evidence,
)
from stc_migration.domain.reconciliation import normalize_null_key


def reconcile_mosaic(
    deployment_dir: Path | str,
    config_path: Path | str,
    *,
    open_ports: Callable[[], tuple[ModelQuery, WarehouseQuery]],
    root_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Compare the Mosaic model's numbers with the warehouse and with Tableau.

    deployment_dir holds the model stage's plan.json and deployment.json.
    config_path is the run's pinned validation profile. open_ports returns two
    functions: one that queries the model grouped by the profile's group column,
    and one that runs SQL on the warehouse.

    Writes the evidence CSVs and validation/<group column>/reconciliation.json,
    marks each metric as reconciled or not in deployment.json, and returns the
    report. `report["passed"]` is true only if every metric matches both the
    SQL reference and the Tableau export within its tolerance.
    """
    deployment = Path(deployment_dir)
    config_file = Path(config_path)
    root = Path(root_dir) if root_dir is not None else Path.cwd()

    state = json.loads((deployment / "deployment.json").read_text())
    plan = json.loads((deployment / "plan.json").read_text())
    config = json.loads(config_file.read_text())
    key = config["group_column"]

    if config["source_table"] != plan["namespace"] + "." + plan["table"]:
        raise ValueError("Validation profile is for a different physical source")
    if not IDENTIFIER.fullmatch(key):
        raise ValueError("Invalid grouping column")

    query_model, query_warehouse = open_ports()
    out = deployment / "validation" / key
    out.mkdir(parents=True, exist_ok=True)

    frame = query_model(state, key, out)

    if any(m not in frame.columns for m in config["metric_columns"]):
        raise ValueError("Requested validation metric is absent from the model")

    frame = frame.rename(columns=config["metric_columns"])
    frame.to_csv(out / "strategy_raw.csv", index=False)

    sql_path = root / config["reference_sql_file"]
    query = sql_path.read_text().split(";")[config["reference_sql_statement_index"]].strip()

    references = query_warehouse(query)

    if config.get("null_key_label"):
        frame, references = normalize_null_key(frame, references, key, config["null_key_label"])

    frame.to_csv(out / "strategy.csv", index=False)

    report = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "runtime_metric_types": frame.attrs.get("strategy_metric_types", {}),
        "source_sha256": plan["source_sha256"],
        "model_id": state["model_id"],
        "filter_context": config["filter_context"],
        "group_column": key,
        "null_key_label": config.get("null_key_label"),
        "scope": "Deployed semantic subset; unsupported calculations and dashboard operations excluded",
        "metric_columns": config["metric_columns"],
        "validation_profile_sha256": sha256(config_file.read_bytes()).hexdigest(),
        "precision_note": config.get("precision_note"),
        "sql_reference_sha256": sha256(query.encode()).hexdigest(),
        "sql": {},
        "tableau": {},
    }

    sql_reports, tableau_reports, passed = reconcile_metric_evidence(
        out_dir=out,
        key=key,
        frame=frame,
        references=references,
        absolute_tolerances=config["absolute_tolerances"],
        tableau_exports=config.get("tableau_exports"),
        root_dir=root,
        header_error=MOSAIC_TABLEAU_HEADER_ERROR,
        shape_error=MOSAIC_TABLEAU_SHAPE_ERROR,
    )
    report["sql"] = sql_reports
    report["tableau"] = tableau_reports
    report["passed"] = passed

    (out / "reconciliation.json").write_text(json.dumps(report, indent=2) + "\n")

    if plan.get("serve_mode", "connect_live") == "connect_live":
        state["publication_status"] = "not_applicable_connect_live"
    state["query_verified"] = True
    state["reconciliation_passed"] = report["passed"]

    for metric in state["metrics"]:
        column = config["metric_columns"].get(metric["name"])
        if column not in report["sql"]:
            metric["status"] = "executed_not_reconciled"
        else:
            metric_passed = (
                report["sql"][column]["passed"]
                and report["tableau"].get(column, {"passed": True})["passed"]
            )
            metric["status"] = (
                "executed_and_reconciled" if metric_passed else "executed_reconciliation_failed"
            )

    temporary = deployment / "deployment.json.tmp"
    temporary.write_text(json.dumps(state, indent=2) + "\n")
    temporary.replace(deployment / "deployment.json")

    return report
