"""Application use case for dashboard reconciliation."""

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Callable

from .ports import DashboardGateway, WarehouseQuery

from stc_migration.application.reconciliation import (
    DASHBOARD_TABLEAU_HEADER_ERROR,
    DASHBOARD_TABLEAU_SHAPE_ERROR,
    reconcile_metric_evidence,
)
from stc_migration.domain.reconciliation import normalize_null_key


def reconcile_dashboard(
    dashboard_dir: Path | str,
    config_path: Path | str,
    *,
    open_ports: Callable[[], tuple[DashboardGateway, WarehouseQuery]],
    charts: bool = False,
    publish_to_own_library: bool = False,
    root_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Compare the saved Strategy dashboard's numbers with the warehouse and Tableau.

    dashboard_dir is the run's dashboard/ folder; config_path the pinned
    validation profile. The profile must cover exactly the dashboard's metrics,
    each with an explicit tolerance.

    With `charts`, the values are read from the saved charts rather than the
    underlying grid. The report is written to validation/reconciliation.json in
    the dashboard journal. Only when everything passes, and
    `publish_to_own_library` is set, is the dashboard published to the user's
    Library.
    """
    dashboard = Path(dashboard_dir)
    config_file = Path(config_path)
    root = Path(root_dir) if root_dir is not None else Path.cwd()

    plan = json.loads((dashboard / "dashboard_plan.json").read_text())
    config = json.loads(config_file.read_text())
    key = config["group_column"]

    source = plan.get("report_source")
    if source is None and plan.get("target_mode") == "mosaic":
        from stc_migration.domain.source_binding import reference_source

        source = reference_source(json.loads((dashboard / "source_ir.json").read_text()), plan)

    if (
        not source
        or config["source_table"] != source["namespace"] + "." + source["table"]
        or key != plan["attribute"]["column"]
    ):
        raise ValueError("Validation profile differs from the dashboard source/grain")

    strategy, query_warehouse = open_ports()
    frame, worker = strategy.query_dashboard(dashboard, plan, key, charts=charts)
    report_metrics = worker.state["report_metrics"]

    if set(config["metric_columns"]) != {m["name"] for m in report_metrics}:
        raise ValueError("Validation profile must cover every dashboard metric")

    frame = frame.rename(columns=config["metric_columns"])

    query = (
        (root / config["reference_sql_file"])
        .read_text()
        .split(";")[config["reference_sql_statement_index"]]
        .strip()
    )

    references = query_warehouse(query)

    if config.get("null_key_label"):
        frame, references = normalize_null_key(frame, references, key, config["null_key_label"])

    out = dashboard / "validation"
    out.mkdir(parents=True, exist_ok=True)
    frame.to_csv(out / "strategy.csv", index=False)

    if set(config["absolute_tolerances"]) != set(config["metric_columns"].values()):
        raise ValueError("Every metric requires an explicit tolerance")

    report = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "dashboard_id": worker.state["dashboard_id"],
        "source_sha256": plan["source_sha256"],
        "plan_sha256": plan["plan_sha256"],
        "binding_scope": worker.state["binding_scope"],
        "consumes_mosaic_model": plan.get("consumes_mosaic_model", True),
        "scope": (
            "Actual persisted bar charts; horizontal orientation/layout require UI evidence"
            if charts
            else "Actual persisted native grid only; source charts/layout/interactions excluded"
        ),
        "chart_mappings": worker.state.get("chart_mappings", []) if charts else [],
        "group_column": key,
        "filter_context": config["filter_context"],
        "runtime_metric_types": frame.attrs.get("strategy_metric_types", {}),
        "sql_reference_sha256": sha256(query.encode()).hexdigest(),
        "validation_profile_sha256": sha256(config_file.read_bytes()).hexdigest(),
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
        header_error=DASHBOARD_TABLEAU_HEADER_ERROR,
        shape_error=DASHBOARD_TABLEAU_SHAPE_ERROR,
    )
    report["sql"] = sql_reports
    report["tableau"] = tableau_reports
    report["passed"] = passed

    worker.save("validation/reconciliation.json", report)
    worker.state["visualization_query_verified"] = True
    worker.state["visualization_reconciliation_passed"] = passed
    worker.checkpoint()
    if passed and publish_to_own_library:
        strategy.publish(worker)

    return report
