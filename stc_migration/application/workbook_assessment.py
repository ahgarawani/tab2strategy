"""Assess one workbook against the same offline routes used by migration runs."""

from collections import Counter

from stc_migration.domain.errors import PipelineError


def desktop_worksheet_names(zones, worksheets):
    for zone in zones:
        if zone.get("name") in worksheets:
            yield zone["name"]
        yield from desktop_worksheet_names(zone["children"], worksheets)


def assess_route(source, dashboard, route, preview_dashboard):
    try:
        visual, _, _ = preview_dashboard(source, dashboard, route, dashboard)
    except ValueError as error:
        return {"status": "needs_review", "reason": str(error)}
    return {
        "status": "needs_reference",
        "reason": "Offline rules matched. Attach genuine Tableau worksheet results before execution.",
        "adapter_revision": visual["revision"],
        "visualizations": [chart["visualization"] for chart in visual["charts"]],
        "metric_rules": [metric["rule"] for metric in visual["metrics"]],
    }


def assess_workbook(
    source, dashboard, *, parse_workbook, digest, preview_dashboard, max_twb, max_twbx
):
    if not source.is_file() or source.suffix.lower() not in (".twb", ".twbx"):
        raise PipelineError("Select an existing native .twb or .twbx workbook.")
    limit = max_twb if source.suffix.lower() == ".twb" else max_twbx
    if source.stat().st_size > limit:
        raise PipelineError("Workbook exceeds the parser size limit.")
    file_hash = digest(source)
    inventory = parse_workbook(source)
    dashboards = inventory["dashboards"]
    if dashboard is not None:
        dashboards = [item for item in dashboards if item["name"] == dashboard]
        if not dashboards:
            names = ", ".join(item["name"] for item in inventory["dashboards"])
            raise PipelineError("Choose --dashboard from: " + (names or "(no dashboards)"))

    worksheets = {sheet["name"]: sheet for sheet in inventory["worksheets"]}
    rows = []
    route_counts = {route: Counter() for route in ("mosaic", "sql", "mixed")}
    blocked = {}
    for item in dashboards:
        name = item["name"]
        routes = {
            route: assess_route(source, name, route, preview_dashboard)
            for route in ("mosaic", "sql")
        }
        routes["mixed"] = {
            "status": "requires_profile",
            "reason": "Evaluate with a mixed validation profile, existing Mosaic model evidence and pinned Tableau exports.",
        }
        for route, outcome in routes.items():
            route_counts[route][outcome["status"]] += 1
            if outcome["status"] == "needs_review":
                blocked.setdefault(outcome["reason"], {}).setdefault(name, []).append(route)
        names = dict.fromkeys(desktop_worksheet_names(item["desktop_zones"], worksheets))
        views = []
        for sheet_name in names:
            sheet = worksheets[sheet_name]
            views.append(
                {
                    "name": sheet_name,
                    "marks": sheet["mark_types"],
                    "rows": sheet["rows_expression"],
                    "columns": sheet["columns_expression"],
                    "encodings": sheet["encodings"],
                    "filter_count": len(sheet["filters"]),
                    "sort_count": len(sheet["sorts"]),
                }
            )
        rows.append(
            {
                "name": name,
                "device_layout_count": item["device_layout_count"],
                "worksheets": views,
                "routes": routes,
            }
        )

    if digest(source) != file_hash:
        raise PipelineError(
            "Source workbook changed during assessment. Assess the saved revision again."
        )
    return {
        "schema_version": 1,
        "scope": "offline_source_and_route_assessment",
        "source": {
            "path": str(source),
            "file_sha256": file_hash,
            "workbook_sha256": inventory["workbook_sha256"],
            "tableau_version": inventory["tableau_version"],
            "datasources": [
                {key: ds[key] for key in ("name", "connection", "table", "joins", "custom_sql")}
                for ds in inventory["datasources"]
            ],
            "worksheet_count": len(worksheets),
            "dashboard_count": len(inventory["dashboards"]),
            "calculation_count": sum(bool(field["formula"]) for field in inventory["fields"]),
            "parameter_count": len(inventory["parameters"]),
            "risk_flags": inventory["risk_flags"],
        },
        "route_counts": {route: dict(counts) for route, counts in route_counts.items()},
        "planning_blockers": [
            {
                "reason": reason,
                "dashboard_count": len(affected),
                "dashboards": [
                    {"name": name, "routes": routes} for name, routes in affected.items()
                ],
            }
            for reason, affected in sorted(
                blocked.items(), key=lambda entry: (-len(entry[1]), entry[0])
            )
        ],
        "dashboards": rows,
    }
